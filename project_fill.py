"""What the vault already knows about a project, gathered as material for the AI (from 2.8.0).

Reads only: the project note, notes and documents of the project, daily notes and files elsewhere that carry the name of the project.
The answer of the AI becomes suggestions like every other one (project_plan.suggest). Nothing here is stored."""
import os
import re
from pathlib import Path

import cockpit as c
import conversation
import einsortieren
import mail_file
import tasks
import workplace

TOTAL = 240000              # characters for one request, about 80,000 tokens
NOTE, TALK, DAY, DOCUMENT, OLDER = 40000, 30000, 8000, 40000, 40000      # characters of one source: enough for a whole presentation with its speaker notes
TALKS, DAYS, DOCUMENTS, NAMED, OLDERS = 30, 40, 30, 12, 3
READABLE = (".md", ".txt", ".docx", ".pptx", ".xlsx", ".pdf", ".odt", ".odp", ".ods", ".rtf") + mail_file.ENDINGS
CLOSED_FORMATS = (".doc", ".ppt", ".xls", ".key", ".pages", ".numbers")        # documents work/place cannot read: they are named, not passed over in silence
ARCHIVE = ("_archiv", "_archive")
COPIES = re.compile(r"sicherung|papierkorb|backup", re.I)
TRANSCRIPT = re.compile(r"transkript|transcript", re.I)
TELLING = re.compile(r"angebot|auftrag|vertrag|leistungsbeschreibung|konzept|projektplan|zeitplan|protokoll|bescheid|offer|contract|scope|schedule|minutes", re.I)
PRIVATE = ("privat", "privates", "private")
ORDER = """Übertrage den Bestand dieses Projekts in die Felder der App. Das Material sind Notizen, Tagesnotizen und Unterlagen, jede Quelle beginnt mit ### und ihrem Titel. Dieser Auftrag geht den allgemeinen Regeln weiter unten vor.
- Nimm nur, was in den Quellen steht. Widersprechen sich zwei Quellen, gilt die neuere. Was als erledigt oder abgesagt beschrieben ist, ist nicht mehr offen.
- Geh die Quellen der Reihe nach vollständig durch, bei Präsentationen jede Folie samt Sprechernotiz. Fahrplan, Zeitstrahl, Leistungen, Arbeitspakete, Zielbild, Messgrößen und Risiken stehen oft in der Mitte oder am Ende.
- Unter „Bisheriger Plan“ steht, was es schon gibt. Wiederhole nichts davon. Ergänze, was dort fehlt und in einer Quelle steht: bei vorhandenen Paketen vor allem starts_on, ends_on, result, done_when und tasks, dazu fehlende milestones und goals.
- Eine Quelle, deren Titel mit „Ältere Fassung“ beginnt, ist überholt. Nimm daraus nur, was die neueren Quellen weder nennen noch ersetzen, und schreib „aus einer älteren Fassung“ in den Text.
- Eine Quelle, deren Titel mit „Verlinkte Notiz“ beginnt, ist Hintergrund und handelt oft von anderen Vorhaben. Nimm daraus nur, was ausdrücklich zu diesem Projekt gehört.
- plan: objective, background, out_of_scope, client_input (was der Kunde liefern oder entscheiden muss) und assumptions (Voraussetzungen, unter denen der Plan gilt), jeweils soweit die Quellen es hergeben.
- goals: drei bis sechs Ziele aus Zielsetzung, Zielbild, erwartetem Nutzen und Messgrößen, jedes mit level. Den Satz darfst du aus dem beschriebenen Zielbild ableiten. Nennt eine Quelle eine Messgröße oder Kennzahl, gehört sie als indicator dazu. baseline, target und due_on nur, wenn die Quelle sie für dieses Projekt nennt. Vergleichswerte anderer Organisationen sind keine Zielwerte.
- milestones: jeder Punkt, an dem laut Fahrplan etwas vorliegt, entschieden oder übergeben wird, zum Beispiel Bekanntmachung, Zuschlag oder Livegang. Steht nur eine Spanne dort („Ende Mai bis Anfang September“), bleibt due_on weg und die Spanne steht in Klammern im Namen.
- Zeitraum eines Pakets: Nennt eine Quelle Monate, ist das eine Angabe und keine Schätzung. „Januar bis Februar 2027“ wird starts_on 2027-01-01 und ends_on 2027-02-28, „bis Ende Januar“ wird nur ends_on. Das Jahr ergibt sich aus der Quelle.
- packages: drei bis zwölf Pakete für die eigene Arbeit in diesem Projekt, mit dem vereinbarten Umfang als Maßstab. Name und Zuschnitt darfst du aus den beschriebenen Leistungen ableiten, Tage, Termine und Personen nicht. Arbeit anderer Beteiligter gehört in milestones oder log, nicht in packages. Ohne Auftrag, etwa im Ehrenamt, ist die eigene Rolle der Maßstab, wenn die Quellen sie beschreiben. Reichen die Quellen nicht für Pakete, lass sie weg.
- Ein Paket, dessen Ergebnis laut Quelle vorliegt oder abgeschlossen ist, bekommt status done. Es gehört zum Bestand und wird nicht weggelassen. strands nur für das, was noch läuft oder ruht: Ein beendeter Strang bleibt weg, seine fertigen Pakete stehen ohne strand da.
- tasks: Was eine Quelle unter einem noch nicht fertigen Paket an einzelnen Leistungen oder Schritten aufzählt, wird je Punkt eine Aufgabe dieses Pakets, als kurze Tätigkeit formuliert. Eine Frist bekommt sie nur, wenn die Quelle für diesen Punkt eine nennt. Jede Aufgabe aus der Quelle „Offene Aufgaben“ gehört mit genau demselben Wortlaut in das passende Paket. Passt keins, lass sie weg, sie steht schon auf dem Board. Weitere Aufgaben nur, wenn eine Quelle sie klar als offen nennt, mit person, wenn laut Quelle jemand anderes sie macht.
- contract: was im Auftrag, Vertrag oder Bescheid steht. people: wer laut den Quellen am Projekt beteiligt ist, nur Namen aus der Liste „Personen“.
- contract nur, wenn es einen Auftrag, Vertrag oder Bescheid gibt, also nicht bei Ehrenamt, Anbahnung oder ohne Mandat. note ist, was schon vereinbart ist, nicht was geplant oder ausgeschrieben werden soll. order_number nur, wenn die Quelle sie als Auftrags- oder Bestellnummer bezeichnet. billing_type nur, wenn die Abrechnung ausdrücklich genannt ist.
- log: höchstens zehn Entscheidungen (decision, status closed) und Vorgaben (frame), die heute noch gelten, dazu höchstens acht offene Fragen, Risiken und anstehende Entscheidungen (status open). Was schon als offene Aufgabe in den Quellen steht, kommt nicht zusätzlich als question oder decision ins log. decision mit status closed nur, wenn die Quelle sagt, dass es entschieden oder vereinbart ist. Vorschläge, nächste Schritte, Empfehlungen und ein Go für eine Weiterarbeit sind keine Entscheidung in der Sache. probability und impact nur, wenn die Quelle sie nennt.
- date ist der Tag, an dem es laut Quelle entschieden oder festgehalten wurde. Nennt der Text keinen, gilt der Tag vor dem Titel der Quelle. Steht auch dort keiner, lass date weg.
- Unsicheres bleibt als unsicher erkennbar: Steht dort „wahrscheinlich“, „geplant“ oder „Schreibweise unklar“, gehört das in den Text. Ein unsicherer einzelner Tag kommt nicht in ein Datumsfeld, sondern als question in log. Für die Monate eines Fahrplans gilt die Regel oben. status eines Strangs oder Pakets nur, wenn die Quelle ihn nennt.
- Nenne jeden Sachverhalt nur einmal, an der Stelle, an der er am besten passt. Beträge, Fristen, Folgeaufträge und Abgrenzungen der eigenen Verantwortung dürfen nicht fehlen, wenn sie in den Quellen stehen. Wer etwas prüft oder entscheidet, steht so da wie in der Quelle.
- state: der heutige Stand. date ist der Tag der jüngsten Quelle mit Datum, aus der er stammt.
- Gib bei jedem Eintrag in milestones, packages, tasks, goals, log, strands und people zusätzlich "origin" an: den ganzen Titel der Quelle nach ###, genau so geschrieben, mit dem Datum davor.
- time, values und evaluation bleiben leer."""


def _text(raw):
    """A note without its head, without the numbers of tasks and without tasks somebody has put aside."""
    body = re.sub(r"\A---\n.*?\n---\n", "", str(raw or "").replace("\r\n", "\n"), flags=re.S)
    return re.sub(r"[ \t]*🆔[ \t]*[\w-]+", "", "\n".join(l for l in body.split("\n") if not re.search(r"(?<!\S)#archiv\b", l))).strip()


def names_of(title):
    """How files call a project: its title and the abbreviation in brackets, „Datenplattform Musterstadt (DPM)“."""
    short = [x for x in re.findall(r"\(([\wÄÖÜäöüß-]{3,12})\)", title) if sum(ch.isupper() for ch in x) >= 3]
    return [x for x in [re.sub(r"\s*\([^)]*\)", "", title).strip()] + short if len(x) >= 8 or x in short]


def _private(vault, p):
    return workplace.label_of(vault, p.get("path") or "") == "privat" or any(x.casefold() in PRIVATE for x in Path(p.get("path") or "").parts)


def _files(vault, folder, skip=(), kinds=READABLE, older=False):
    """Files below a folder, without hidden and private folders and without the folders in skip. older: only what lies in an archive folder inside it."""
    out, root = [], vault / folder
    for d, dirs, names in os.walk(root):
        rel = Path(d).relative_to(vault).as_posix()
        kept = any(x.casefold() in ARCHIVE for x in Path(rel).parts[len(Path(folder).parts):])
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and (not x.startswith("_") or older and x.casefold() in ARCHIVE) and x.casefold() not in PRIVATE and rel + "/" + x not in skip)
        out += [rel + "/" + x for x in sorted(names) if not x.startswith((".", "~$")) and x.lower().endswith(kinds) and kept == older]
    return out


def _read(vault, rel, limit):
    """(text, was something cut off?). Conversations that are closed to the AI stay unread."""
    p = vault / rel
    if not c.inside(vault, p) or not p.is_file() or conversation.is_closed(p):
        return "", False
    text = _text(c.read(p)) if rel.lower().endswith(".md") else einsortieren.lesen(p, 10 * TOTAL, speaker=True)["text"].strip()
    return einsortieren._kuerzen(text, limit) if len(text) > limit else text, len(text) > limit


def _day_of(vault, rel):
    """The day a note itself names, in its file name or in its head. The day the file was changed says nothing about its content."""
    m = c.DATE_IN_NAME.match(Path(rel).name) or re.search(r"\A---\n(?:.*\n)*?(?:datum|date):[ \t]*[\"']?(\d{4}-\d{2}-\d{2})", c.read(vault / rel).replace("\r\n", "\n").split("\n---")[0], re.I)
    return m.group(1) if m else ""


def _changed(vault, rel):
    try:
        return (vault / rel).stat().st_mtime
    except OSError:
        return 0


def _days(p):
    """Sections of the daily notes in full. The project page shows them shortened."""
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    hit = ix and ix.find(p["name"], "projekt")
    if not hit:
        return [(x["date"], x["h"], "\n".join(x["p"])) for x in workplace.daily_sections(p, DAYS)]
    return [(x["datum"], x["h"], _text("\n".join(x["text"]))) for x in workplace.sections_of(ix, hit["rel"])[:DAYS]]


def linked_notes(vault, note, hidden, used=()):
    """Notes anywhere in the vault that the main note points to, for example a collection of material, also from folders work/place does not list.
    Persons, organisations, appointments, days, private folders and copies stay out."""
    links = [x for x in dict.fromkeys(m.group(1).strip().lstrip("/").removesuffix(".md") for m in c.WIKI_RE.finditer(note or "")) if x]
    want, stems = {Path(x).name.casefold() for x in links}, {}
    if not want:
        return []
    for d, dirs, names in os.walk(vault):
        rel = Path(d).relative_to(vault).as_posix()
        dirs[:] = sorted(x for x in dirs if not x.startswith((".", "_")) and x.casefold() not in PRIVATE and not COPIES.search(x) and (x if rel == "." else rel + "/" + x) not in hidden | {"Personen", "Organisationen", "Termine", c.PATHS["daily"], c.PATHS["inbox"]})
        for x in names:
            if x.lower().endswith(".md") and x[:-3].casefold() in want:
                stems.setdefault(x[:-3].casefold(), []).append(x if rel == "." else rel + "/" + x)
    out = []
    for link in links:
        L = [x for x in stems.get(Path(link).name.casefold(), []) if "/" not in link or x.removesuffix(".md").endswith(link)]
        if len(L) == 1 and L[0] not in out and L[0] not in used and workplace.label_of(vault, L[0]) != "privat":
            out.append(L[0])
    return out[:NAMED]


def gather(vault, name, waiting=(), total=TOTAL):
    """Everything the vault says about one project: ([(title, text)], [(name, reason)]), the most telling sources first, at most total characters.
    The second list names what was not read or not read to the end, so that nobody takes silence for „read everything“.
    waiting: open tasks of the project, see open_tasks()."""
    p, every = workplace.project(name), workplace.projects()
    others = {x["dir"] for x in every if x.get("is_dir") and x["name"] != p["name"] and x["dir"] != p.get("dir")}
    hidden = {x["dir"] for x in every if x.get("is_dir") and x["name"] != p["name"] and _private(vault, x)}
    out, used, missed, late = [], set(), [], []

    def add(title, text, cut=False):
        title = re.sub(r"\s+", " ", title).strip()
        if text and len(text) > 2:
            out.append((title if title not in {t for t, _, _ in out} else "%s (%d)" % (title, len(out)), text, cut))

    def take(rel, limit, title=""):
        if not rel or rel in used:
            return
        used.add(rel)
        text, cut = _read(vault, rel, limit)
        if len(text) > 2:
            add(title or Path(rel).stem.lstrip("! "), text, cut)
        elif not rel.lower().endswith(".md"):
            missed.append((Path(rel).name, "kein lesbarer Text"))

    def take_note(n):
        if TRANSCRIPT.search(n["rel"]) and n not in late:          # the summary comes first, the word-for-word record when there is room
            return late.append(n)
        day = _day_of(vault, n["rel"])
        title = ("Terminvorbereitung: " if n["kind"] == "prep" else "") + n["title"]
        take(n["rel"], TALK, "%s, %s" % (day, title) if day else title)

    note = c.read(vault / p["path"]) if p.get("path") else ""
    take(p.get("path"), NOTE, "Projektnotiz")
    add("Offene Aufgaben", "\n".join("- " + t + (" (%s)" % about if about else "") for t, about in waiting))
    plan = {"projektplan " + p["name"].casefold()}               # written by work/place from the database, not a source
    own = [rel for rel in _files(vault, p["dir"], others) if Path(rel).stem.lstrip("! ").casefold() not in plan] if p.get("is_dir") else []
    documents = [rel for rel in own if not re.search(r"/(?:Gespräche|Artefakte)/[^/]+\.md$", rel) and rel != p.get("path")]
    documents.sort(key=lambda x: (not TELLING.search(Path(x).stem), -_changed(vault, x)))
    for rel in documents[:DOCUMENTS]:
        take(rel, DOCUMENT, Path(rel).name)
    missed += [(Path(rel).name, "mehr als %d Unterlagen" % DOCUMENTS) for rel in documents[DOCUMENTS:]]
    notes = workplace.notes_of(vault, p["dir"]) if p.get("is_dir") else []
    for n in notes[:TALKS]:
        take_note(n)
    missed += [(n["title"], "mehr als %d Notizen" % TALKS) for n in notes[TALKS:]]
    days = _days(p)
    shown = {day for day, _, _ in days}
    for m in c.WIKI_RE.finditer(note or ""):                     # a day the main note points to, although nothing in it names the project
        d = c.DATE_IN_NAME.match(Path(m.group(1).strip()).name)
        if d and Path(m.group(1).strip()).name.removesuffix(".md") == d.group(1) and d.group(1) not in shown:
            shown.add(d.group(1))
            missed.append(("Tagesnotiz " + d.group(1), "kein Abschnitt nennt dieses Projekt"))
    for day, head, text in days:
        add("%s, Tagesnotiz: %s" % (day, head.lstrip("! ")), text[:DAY], len(text) > DAY)
    for n in workplace.related_notes(vault, p, every):
        take_note(n)
    around = _files(vault, c.PATHS["projects"], hidden) + _files(vault, c.PATHS["cockpit"] + "/Briefings")
    by_name = {}
    for rel in around:
        by_name.setdefault(Path(rel).name.casefold(), rel)
    for m in c.WIKI_RE.finditer(note or ""):
        t = m.group(1).strip().lstrip("/")
        rel = next((x for x in (t, t + ".md") if x in around), None) or next((by_name[x] for x in (Path(t).name.casefold(), Path(t).name.casefold() + ".md") if x in by_name), None)
        take(rel, TALK if rel and rel.endswith(".md") else DOCUMENT)
    calls = [re.compile(r"(?<!\w)%s(?!\w)" % re.escape(x), re.I) for x in names_of(p["name"])]
    named = [rel for rel in around if any(rx.search(Path(rel).stem) for rx in calls) and rel not in used and Path(rel).stem.lstrip("! ").casefold() not in plan and "aktualisiert" not in rel]
    for rel in sorted(named, key=lambda x: _changed(vault, x), reverse=True)[:NAMED]:
        take(rel, TALK)
    for rel in linked_notes(vault, note, hidden, used):
        take(rel, TALK, "Verlinkte Notiz: " + Path(rel).stem)
    older = sorted(_files(vault, p["dir"], others, older=True), key=lambda x: _changed(vault, x), reverse=True) if p.get("is_dir") else []
    for rel in older[:OLDERS]:
        take(rel, OLDER, "Ältere Fassung: " + Path(rel).name)
    missed += [(Path(rel).name, "ältere Fassung im Archiv") for rel in older[OLDERS:]]
    for n in list(late):
        take_note(n)
    missed += [(Path(rel).name, "Dateiformat nicht lesbar") for rel in (_files(vault, p["dir"], others, CLOSED_FORMATS) if p.get("is_dir") else [])]
    left, L = total, []
    for title, text, cut in out:
        if left < 200:
            missed.append((title, "kein Platz mehr"))
            continue
        L.append((title, text[:left]))
        if cut or len(text) > left:
            missed.append((title, "nur teilweise gelesen"))
        left -= len(L[-1][1])
    return L, missed


def sources(vault, name, waiting=(), total=TOTAL):
    """Only the sources that were read, see gather()."""
    return gather(vault, name, waiting, total)[0]


def material(L):
    """The sources as one text. A line inside a source never looks like the head of another one."""
    return "\n\n".join("### %s\n%s" % (title, re.sub(r"^###", "####", text, flags=re.M)) for title, text in L)


def open_tasks(k, pid):
    """Open tasks of a project that stand in no package, as [(text, note about it)]."""
    out = []
    for t in tasks.rows(k, where="a.projekt_id = ? AND a.package_id IS NULL AND a.log_id IS NULL", args=(pid,)):
        about = [t["frist"] and "bis " + t["frist"], tasks.names(t, "does") and "macht: " + ", ".join(tasks.names(t, "does")), tasks.names(t, "gets") and "für: " + ", ".join(tasks.names(t, "gets"))]
        out.append((t["text"], ", ".join(x for x in about if x)))
    return out


def waiting(vault, k, project_status):
    """Running projects nobody has filled yet: no package, and the AI has never suggested anything. Private ones stay out."""
    known = {x["path"]: x for x in workplace.projects() if x.get("path")}
    empty = {r[0] for r in k.db.execute("SELECT id FROM projekt p WHERE NOT EXISTS (SELECT 1 FROM work_package w WHERE w.projekt_id = p.id AND w.deleted IS NULL) "
                                        "AND NOT EXISTS (SELECT 1 FROM suggestion s WHERE s.projekt_id = p.id AND NOT %s)" % tasks.ABOUT_EXISTING)}
    return [{"id": r["id"], "name": known[r["notiz_pfad"]]["name"]} for r in sorted(k.rows("projekt"), key=lambda r: r["name"].casefold())
            if r["id"] in empty and r["phase"] in project_status.RUNNING and not r["paused"] and r["notiz_pfad"] in known and not _private(vault, known[r["notiz_pfad"]])]
