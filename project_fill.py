"""What the vault already knows about a project, gathered as material for the AI (from 2.8.0).

Reads only: the project note, notes and documents of the project, daily notes and files elsewhere that carry the name of the project.
The answer of the AI becomes suggestions like every other one (project_plan.suggest). Nothing here is stored."""
import os
import re
from pathlib import Path

import cockpit as c
import conversation
import einsortieren
import tasks
import workplace

TOTAL = 80000               # characters for one request
NOTE, TALK, DAY, DOCUMENT = 16000, 4000, 2000, 6000
TALKS, DAYS, DOCUMENTS, NAMED = 10, 20, 12, 8
READABLE = (".md", ".txt", ".docx", ".pptx", ".xlsx", ".pdf", ".odt", ".odp", ".ods", ".rtf")
TELLING = re.compile(r"angebot|auftrag|vertrag|leistungsbeschreibung|konzept|projektplan|zeitplan|protokoll|bescheid|offer|contract|scope|schedule|minutes", re.I)
PRIVATE = ("privat", "privates", "private")
ORDER = """Übertrage den Bestand dieses Projekts in die Felder der App. Das Material sind Notizen, Tagesnotizen und Unterlagen, jede Quelle beginnt mit ### und ihrem Titel.
- Nimm nur, was in den Quellen steht. Widersprechen sich zwei Quellen, gilt die neuere. Was als erledigt oder abgesagt beschrieben ist, ist nicht mehr offen.
- packages: drei bis zehn Pakete für die eigene Arbeit in diesem Projekt, mit dem vereinbarten Umfang als Maßstab. Name und Zuschnitt darfst du aus den beschriebenen Leistungen ableiten, Tage, Termine und Personen nicht. Arbeit anderer Beteiligter gehört in milestones oder log, nicht in packages. Ohne Auftrag, etwa im Ehrenamt, ist die eigene Rolle der Maßstab, wenn die Quellen sie beschreiben. Reichen die Quellen nicht für Pakete, lass sie weg.
- Ein Paket, dessen Ergebnis laut Quelle vorliegt oder abgeschlossen ist, bekommt status done. Es gehört zum Bestand und wird nicht weggelassen. strands nur für das, was noch läuft oder ruht: Ein beendeter Strang bleibt weg, seine fertigen Pakete stehen ohne strand da.
- tasks: Jede Aufgabe aus der Quelle „Offene Aufgaben“ gehört mit genau demselben Wortlaut in das passende Paket. Passt keins, lass sie weg, sie steht schon auf dem Board. Weitere Aufgaben nur, wenn eine Quelle sie klar als offen nennt, mit person, wenn laut Quelle jemand anderes sie macht.
- contract: was im Auftrag, Vertrag oder Bescheid steht. people: wer laut den Quellen am Projekt beteiligt ist, nur Namen aus der Liste „Personen“.
- contract nur, wenn es einen Auftrag, Vertrag oder Bescheid gibt, also nicht bei Ehrenamt, Anbahnung oder ohne Mandat. note ist, was schon vereinbart ist, nicht was geplant oder ausgeschrieben werden soll. order_number nur, wenn die Quelle sie als Auftrags- oder Bestellnummer bezeichnet. billing_type nur, wenn die Abrechnung ausdrücklich genannt ist.
- log: höchstens zehn Entscheidungen (decision, status closed) und Vorgaben (frame), die heute noch gelten, dazu höchstens acht offene Fragen, Risiken und anstehende Entscheidungen (status open). Was schon als offene Aufgabe in den Quellen steht, kommt nicht zusätzlich als question oder decision ins log. decision mit status closed nur, wenn die Quelle sagt, dass es entschieden oder vereinbart ist. Vorschläge, nächste Schritte, Empfehlungen und ein Go für eine Weiterarbeit sind keine Entscheidung in der Sache. probability und impact nur, wenn die Quelle sie nennt.
- date ist der Tag, an dem es laut Quelle entschieden oder festgehalten wurde. Nennt der Text keinen, gilt der Tag vor dem Titel der Quelle. Steht auch dort keiner, lass date weg.
- Unsicheres bleibt als unsicher erkennbar: Steht dort „wahrscheinlich“, „geplant“ oder „Schreibweise unklar“, gehört das in den Text. Ein unsicherer Termin kommt nicht in ein Datumsfeld, sondern als question in log. status eines Strangs oder Pakets nur, wenn die Quelle ihn nennt.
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


def _files(vault, folder, skip=()):
    """Readable files below a folder, without hidden and private folders and without the folders in skip."""
    out, root = [], vault / folder
    for d, dirs, names in os.walk(root):
        rel = Path(d).relative_to(vault).as_posix()
        dirs[:] = sorted(x for x in dirs if not x.startswith((".", "_")) and x.casefold() not in PRIVATE and rel + "/" + x not in skip)
        out += [rel + "/" + x for x in sorted(names) if not x.startswith((".", "~$")) and x.lower().endswith(READABLE)]
    return out


def _read(vault, rel, limit):
    p = vault / rel
    if not c.inside(vault, p) or not p.is_file() or conversation.is_closed(p):
        return ""
    return _text(c.read(p))[:limit] if rel.lower().endswith(".md") else einsortieren.lesen(p, limit)["text"].strip()[:limit]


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
    L = sorted((x for x in ix.sections if x["projekt"] == hit["rel"]), key=lambda x: x["datum"], reverse=True)[:DAYS]
    return [(x["datum"], x["h"], _text("\n".join(x["text"]))) for x in L]


def sources(vault, name, waiting=()):
    """[(title, text)] for one project, the most telling ones first, at most TOTAL characters.
    waiting: open tasks of the project, see open_tasks()."""
    p, every = workplace.project(name), workplace.projects()
    others = {x["dir"] for x in every if x.get("is_dir") and x["name"] != p["name"] and x["dir"] != p.get("dir")}
    hidden = {x["dir"] for x in every if x.get("is_dir") and x["name"] != p["name"] and _private(vault, x)}
    out, used = [], set()

    def add(title, text):
        title = re.sub(r"\s+", " ", title).strip()
        if text and len(text) > 2:
            out.append((title if title not in {t for t, _ in out} else "%s (%d)" % (title, len(out)), text))

    def take(rel, limit, title=""):
        if rel and rel not in used:
            used.add(rel)
            add(title or Path(rel).stem.lstrip("! "), _read(vault, rel, limit))

    note = c.read(vault / p["path"]) if p.get("path") else ""
    take(p.get("path"), NOTE, "Projektnotiz")
    add("Offene Aufgaben", "\n".join("- " + t + (" (%s)" % about if about else "") for t, about in waiting))
    for n in (workplace.notes_of(vault, p["dir"]) if p.get("is_dir") else [])[:TALKS]:
        day = _day_of(vault, n["rel"])
        take(n["rel"], TALK, "%s, %s" % (day, n["title"]) if day else n["title"])
    for day, head, text in _days(p):
        add("%s, Tagesnotiz: %s" % (day, head.lstrip("! ")), text[:DAY])
    around = _files(vault, c.PATHS["projects"], hidden) + _files(vault, c.PATHS["cockpit"] + "/Briefings")
    by_name = {}
    for rel in around:
        by_name.setdefault(Path(rel).name.casefold(), rel)
    for m in c.WIKI_RE.finditer(note or ""):
        t = m.group(1).strip().lstrip("/")
        rel = next((x for x in (t, t + ".md") if x in around), None) or next((by_name[x] for x in (Path(t).name.casefold(), Path(t).name.casefold() + ".md") if x in by_name), None)
        take(rel, TALK)
    calls = [re.compile(r"(?<!\w)%s(?!\w)" % re.escape(x), re.I) for x in names_of(p["name"])]
    named = [rel for rel in around if any(rx.search(Path(rel).stem) for rx in calls) and rel not in used]
    for rel in sorted(named, key=lambda x: _changed(vault, x), reverse=True)[:NAMED]:
        take(rel, TALK)
    own = [rel for rel in _files(vault, p["dir"], others) if not re.search(r"/(?:Gespräche|Artefakte)/[^/]+\.md$", rel) and rel not in used] if p.get("is_dir") else []
    for rel in sorted(own, key=lambda x: (not TELLING.search(Path(x).stem), -_changed(vault, x)))[:DOCUMENTS]:
        take(rel, DOCUMENT, Path(rel).name)
    left, L = TOTAL, []
    for title, text in out:
        if left < 200:
            break
        L.append((title, text[:left]))
        left -= len(L[-1][1])
    return L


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
