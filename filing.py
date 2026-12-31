"""Where a file lies: folders of the vault, places a file may go to, a first guess and the move itself.
A file lies in exactly one place. Lists, the daily note and the project only link to it."""
import os
import re
import sqlite3
import unicodedata
from pathlib import Path

import aufgaben
import cockpit as c
import conversation
import einsortieren
import vorlagen

HIDDEN = {"node_modules", "__pycache__"}
RESOURCES = re.compile(r"(\d+ )?(Ressourcen|Resources)")
RULES = {"claude.md", "claude.local.md", "agents.md", "gemini.md", "skill.md"}        # what the AI reads before it works
READS = ("Quellen.md",)                                          # in the folder of work/place: lists it works from …
WRITES = ("Veranstaltungen.md", "Nachrichten.md", "Kalender.md", "Hinweise für Vorbereitungen.md", "Board-Vorschläge.md", "Claude-Zugang.md")      # … and pages it writes
OWN = ("System", "Papierkorb", "Personen", "Organisationen", "Termine")        # folders work/place writes itself


def _tidy(rel):
    return str(rel or "").replace("\\", "/").strip().strip("/")


def loose():
    """The folder for documents without a project."""
    return c.PATHS["cockpit"] + "/Dokumente"


def shut(rel):
    """True for a folder nothing is put into by hand: inbox, daily notes, the folders of work/place and hidden ones."""
    parts = _tidy(rel).split("/")
    under = lambda top: bool(top) and (_tidy(rel) + "/").startswith(top + "/")
    if not parts[0] or any(p.startswith((".", "_")) or p in HIDDEN for p in parts) or parts[0] in OWN and not under(loose()):
        return True
    return under(c.PATHS.get("inbox")) or under(c.PATHS.get("daily")) or under(c.PATHS.get("cockpit")) and not under(loose()) or _tidy(rel) == c.PATHS.get("projects")


def level(vault, rel="", files=False):
    """One folder of the vault: {"dirs": [{rel, name, more, no}], "files": [...]}. more: something in it can be shown (with files: folders or files), no: nothing can be put there."""
    root = vault.resolve()
    d = (root / _tidy(rel)).resolve()
    if not c.inside(root, d) or not d.is_dir():
        raise c.Conflict("Diesen Ordner gibt es nicht mehr.")
    seen = lambda n: not n.startswith((".", "~$")) and n not in HIDDEN and not n.endswith(".cockpit-tmp") and n.lower() not in c.SYSTEMDATEIEN
    dirs, out = [], []
    for e in sorted(os.scandir(d), key=lambda e: e.name.casefold()):
        if not seen(e.name):
            continue
        r = (d / e.name).relative_to(root).as_posix()
        try:
            if e.is_dir():
                with os.scandir(e.path) as inside:
                    more = any(seen(x.name) and (files or x.is_dir()) for x in inside)
                dirs.append({"rel": r, "name": e.name, "more": more, "no": shut(r)})
            elif files:
                st = e.stat()
                out.append({"rel": r, "name": e.name, "ext": Path(e.name).suffix.lower().lstrip("."), "mtime": c.dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes")})
        except OSError:
            continue
    return {"dir": d.relative_to(root).as_posix() if d != root else "", "dirs": dirs, "files": out}


def usual_folders(vault, shared=""):
    """The folders somebody needs every day: inbox, projects, resources and the folder for the documents of all projects (shared). They start as favourites."""
    root = vault.resolve()
    res = [e.name for e in os.scandir(root) if RESOURCES.fullmatch(e.name) and e.is_dir()]
    return [r for r in dict.fromkeys(_tidy(x) for x in (c.PATHS["inbox"], c.PATHS["projects"], *sorted(res), shared)) if r and (root / r).is_dir()]


def favorite_level(vault, favorites, shared="", files=False):
    """The favourite folders side by side, in the shape of level(), wherever they lie: the usual ones first, the others by name. open: the projects come unfolded."""
    root, first = vault.resolve(), usual_folders(vault, shared)
    have = {_tidy(x) for x in favorites}
    want = [x for x in first if x in have] + sorted((x for x in have if x not in first and (root / x).is_dir()), key=lambda x: (x.rpartition("/")[2].casefold(), x))
    ups = {u: {d["rel"]: d for d in level(vault, u, files)["dirs"]} for u in {r.rpartition("/")[0] for r in want}}
    dirs = [ups[r.rpartition("/")[0]].get(r) for r in want]
    dirs = [dict(d, open=True) if d["rel"] == c.PATHS["projects"] else d for d in dirs if d]
    return {"dir": "", "dirs": dirs, "files": []}


def check(vault, rel):
    """The folder as a path in the vault, or an error that says why nothing can be put there."""
    root, rel = vault.resolve(), _tidy(rel)
    d = (root / rel).resolve()
    if not rel or d == root or not c.inside(root, d):
        raise c.Conflict("Bitte einen Ordner wählen.")
    rel = d.relative_to(root).as_posix()
    if shut(rel):
        raise c.Conflict("In diesen Ordner legt work/place selbst ab. Bitte einen anderen wählen.")
    if not d.is_dir() and d.name != "Dokumente":        # „Dokumente“ of a project or client appears with its first file
        raise c.Conflict("Diesen Ordner gibt es nicht mehr.")
    return rel


def project_of(projects, rel):
    """The project whose folder holds this path, or None."""
    return next((p for p in sorted((p for p in projects if p.get("is_dir") and p.get("dir")), key=lambda p: -len(p["dir"])) if (_tidy(rel) + "/").startswith(p["dir"] + "/")), None)


def _said(text, name):
    return len(re.findall(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I)) if len(name) >= 4 else 0


def guess(vault, projects, text="", project="", client="", path=""):
    """A place without asking the AI: {"dir", "project", "why"}. A project that is named wins, then the file it is made from, then a name in the text."""
    P = [p for p in projects if p.get("is_dir") and p.get("dir")]
    docs = lambda p, why: {"dir": p["dir"] + "/Dokumente", "project": p["name"], "why": why}
    p = next((p for p in P if p["name"] == project), None)
    if p:
        return docs(p, "")
    if path:
        p, here = project_of(P, path), _tidy(path).rsplit("/", 1)[0] if "/" in _tidy(path) else ""
        if p:
            return docs(p, "") if here in (p["dir"], p["dir"] + "/Gespräche") else {"dir": here, "project": p["name"], "why": ""}
        if here and not shut(here):
            return {"dir": here, "project": "", "why": "Neben der Datei, aus der es entsteht."}
    hits = sorted(((max(_said(text, n) for n in (p["name"], p.get("title") or "")), len(p["name"]), i) for i, p in enumerate(P)), reverse=True)
    if hits and hits[0][0] and (len(hits) == 1 or hits[0][:2] > hits[1][:2]):
        p = P[hits[0][2]]
        return docs(p, "Im Text steht „%s“." % p["name"])
    if not client:
        named = [k for k in {p.get("kunde") or "" for p in P} if _said(text, k)]
        client = named[0] if len(named) == 1 else ""
    d = vorlagen.out_dir(vault, client, "")
    return {"dir": d, "project": "", "why": "Es ist kein Projekt genannt." if d == loose() else ""}


def written(k, rel):
    """What the database writes this file for: "plan" (project plan), "contact" (person, organisation) or "". Such a file is an output, never a source."""
    try:
        r = k.db.execute("SELECT ref_id FROM spiegel WHERE pfad = ?", (rel,)).fetchone()
    except sqlite3.OperationalError:
        r = None
    return "" if not r else "plan" if str(r[0]).startswith("plan-") else "contact" if rel.startswith(("Personen/", "Organisationen/")) else ""


def frozen(k, rel):
    """Why the text of this file stays as it is, or "". An issued invoice and a sent offer say what the client has in hand, a file written from the database follows the database."""
    out = written(k, rel)
    if out:
        return "work/place schreibt diese Datei aus dem Projekt. Ändere den Plan im Projekt." if out == "plan" else "work/place schreibt diese Datei aus den Kontakten. Ändere die Angaben beim Kontakt."
    try:
        if k.db.execute("SELECT 1 FROM invoice WHERE status <> 'draft' AND deleted IS NULL AND ? IN (file_path, xml_path, pdf_path, sheet_path)", (rel,)).fetchone():
            return "Das ist eine gestellte Rechnung. Sie lässt sich ansehen, aber nicht mehr ändern."
        if k.db.execute("SELECT 1 FROM document_version WHERE file_path = ? AND status <> 'draft' AND deleted IS NULL", (rel,)).fetchone():
            return "Dieser Stand ist beim Kunden. Er lässt sich ansehen, aber nicht mehr ändern."
    except sqlite3.OperationalError:
        pass
    return ""


def guard(rel):
    """Why this file is changed only after a warning, or "". It steers the AI or work/place, a slip in it does harm nobody sees at once.
    Notes, daily notes, documents and everything in a project stay as they are."""
    rel = _tidy(unicodedata.normalize("NFC", str(rel or "")))
    parts = rel.split("/")
    if parts[-1].casefold() in RULES or any(p.startswith(".") for p in parts):
        return "Diese Datei enthält Regeln, nach denen die KI in deinem Vault arbeitet."
    up = rel.rpartition("/")[0]
    if up in (_tidy(c.PATHS["cockpit"]), "System"):
        return "Aus dieser Datei liest work/place Angaben für seine Arbeit." if parts[-1] in READS else "Diese Datei schreibt work/place selbst." if parts[-1] in WRITES else ""
    return "Diese Datei schreibt work/place selbst." if up == _tidy(c.PATHS["cockpit"]) + "/Briefings" and parts[-1] in c.SPECIAL else ""


def hold(vault, rel, k=None):
    """Why this file stays where it is, or ""."""
    kind = aufgaben._kind(rel)[0]
    if kind == "haupt":
        return "Das ist die Projektnotiz, sie bleibt im Ordner ihres Projekts."
    if kind == "daily":
        return "Eine Daily Note bleibt an ihrem Tag."
    if shut(rel.rsplit("/", 1)[0]) and not rel.startswith(c.PATHS["inbox"] + "/"):
        return "Diese Datei verwaltet work/place selbst, sie bleibt an ihrem Ort."
    if k:
        if written(k, rel):         # moved away, the next change would write it again at the old place
            return "Diese Datei schreibt work/place selbst, sie bleibt an ihrem Ort."
        try:
            if k.db.execute("SELECT 1 FROM invoice WHERE ? IN (file_path, xml_path, pdf_path, sheet_path) UNION SELECT 1 FROM document_version WHERE file_path = ?", (rel, rel)).fetchone():
                return "Diese Datei gehört zu einer Rechnung, einem Angebot oder einem Bericht und bleibt an ihrem Ort."
        except sqlite3.OperationalError:
            pass
    return ""


STANDARD = ("Dokumente", "Gespräche", "Artefakte", "Vorlagen", "_Archiv", "Gemeinsam")        # work/place looks for these names in a project, at a client and at the top
NAME_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?")


def folder_keep(vault, rel, projects, more=()):
    """Why this folder keeps its name and its place, or "". more: further folders work/place uses, from the settings and the database."""
    rel = _tidy(rel)
    holds = lambda x: bool(x) and (_tidy(x) + "/").startswith(rel + "/")
    if shut(rel) or any(holds(x) for x in (*c.PATHS.values(), loose(), *more)):
        return "Diesen Ordner benutzt work/place selbst. Name und Ort bleiben."
    if any(holds(p["dir"]) for p in projects if p.get("is_dir") and p.get("dir")):
        return "Das ist der Ordner eines Projekts. Umbenennen geht auf der Seite des Projekts." if any(rel == p.get("dir") for p in projects) else "In diesem Ordner liegen Projekte. Name und Ort bleiben."
    up, name = rel.rsplit("/", 1) if "/" in rel else ("", rel)
    if up == c.PATHS["projects"]:
        return "Das ist der Ordner eines Kunden. Name und Ort bleiben."
    if name == "Vorlagen" or name in STANDARD and (not up or up.rsplit("/", 1)[0] == c.PATHS["projects"] or any(up == p.get("dir") for p in projects)):
        return "Diesen Ordner benutzt work/place selbst. Name und Ort bleiben."
    return ""


def new_name(name, ext=""):
    """A name for a file or folder that works on Windows and macOS, or an error that says what is wrong."""
    name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(name or ""))).strip()
    if not name:
        raise c.Conflict("Bitte einen Namen eintragen.")
    if NAME_BAD.search(name):
        raise c.Conflict('Diese Zeichen gehen in einem Namen nicht: \\ / : * ? " < > |')
    if name.startswith((".", "_", "~$")) or name.endswith(".") and not ext or RESERVED.fullmatch(name) or name in HIDDEN:
        raise c.Conflict("„%s“ geht als Name nicht. Bitte einen anderen wählen." % name)
    if len(name + ext) > 120:
        raise c.Conflict("Der Name ist zu lang. Es gehen höchstens 120 Zeichen.")
    return name + ext


def inside(vault, rel):
    """Paths of all files in a folder, also in folders below it."""
    root = vault.resolve()
    return sorted(f.relative_to(root).as_posix() for f in (root / _tidy(rel)).rglob("*") if f.is_file())


def give_name(vault, rel, name):
    """Give a file or folder another name in the same place. Never overwrites, returns its new path. A file keeps its ending."""
    rel = _tidy(rel)
    f = vault.resolve() / rel
    if not rel or not c.inside(vault, f) or not f.exists():
        raise c.Conflict("Das gibt es nicht mehr. Bitte neu wählen.")
    name = new_name(name, f.suffix if f.is_file() else "")
    if name == f.name:
        return rel
    to = f.parent / name
    with c._write_lock:
        if to.exists():
            if not os.path.samefile(f, to):
                raise c.Conflict("„%s“ gibt es in diesem Ordner schon." % name)
            was, f = f.name, einsortieren.verschieben(f, f.parent, "~umbenennen " + name)          # only capital letters change: Windows and macOS see the same name
            try:
                return einsortieren.verschieben(f, f.parent, name).relative_to(vault.resolve()).as_posix()
            except Exception:
                einsortieren.verschieben(f, f.parent, was)
                raise
        return einsortieren.verschieben(f, f.parent, name).relative_to(vault.resolve()).as_posix()


def folder_new(vault, up, name):
    """A new folder inside a folder things may be put into. Returns its path."""
    rel = check(vault, up) + "/" + new_name(name)
    d = vault.resolve() / rel
    if d.exists():
        raise c.Conflict("„%s“ gibt es in diesem Ordner schon." % d.name)
    d.mkdir(parents=True)
    return rel


def link_forms(moved, short=True):
    """[(old text, new text)] of the links to these files. A link may leave out the folder, then only the name counts (short)."""
    out = []
    for old, new in moved.items():
        a, b = old.rsplit("/", 1)[-1], new.rsplit("/", 1)[-1]
        for x, y in ((old, new), (a, b)) if short and a != b else ((old, new),):
            marks = [("[[", ("]]", "|", "#"))] + ([("`", ("`",))] if x == old else [])
            out += [(o + p + e, o + q + e) for p, q in ((x, y), (x[:-3], y[:-3]))[:2 if x.endswith(".md") else 1] for o, ends in marks for e in ends]
    return out


def still_linked(vault, moved, rels, short=True):
    """Which of these notes still name the old path."""
    forms, out = [a for a, _ in link_forms(moved, short)], []
    for rel in rels:
        try:
            t = (vault / rel).read_text(encoding="utf-8-sig", errors="ignore")
        except OSError:
            continue
        if any(a in t for a in forms):
            out.append(rel)
    return out


def relink(vault, moved, projects, short=True):
    """Links in the daily notes and project notes follow the files. moved: {old path: new path}. short: also links that hold only the name. Returns the notes that changed."""
    moved = {a: b for a, b in moved.items() if a != b}
    if not moved:
        return []
    forms = link_forms(moved, short)
    base = vault / c.PATHS["daily"]
    notes = [f.relative_to(vault).as_posix() for f in base.rglob("*.md")] if base.is_dir() else []
    out = []
    for rel in notes + [p["path"] for p in projects if p.get("path")]:
        try:
            t = (vault / rel).read_text(encoding="utf-8-sig", errors="ignore")
        except OSError:
            continue
        if not any(a in t for a, _ in forms):
            continue

        def follow(n):
            for i, l in enumerate(n.lines):
                for a, b in forms:
                    l = l.replace(a, b)
                n.lines[i] = l
        conversation.change_note(vault, rel, follow)
        out.append(rel)
    return out


def move(vault, rel, folder):
    """Put one file into another folder. Never overwrites, returns its new path."""
    f = vault / _tidy(rel)
    if not c.inside(vault, f) or not f.is_file():
        raise c.Conflict("Die Datei gibt es nicht mehr.")
    d = vault.resolve() / check(vault, folder)
    if d == f.resolve().parent:
        return rel
    with c._write_lock:
        return einsortieren.verschieben(f, d).resolve().relative_to(vault.resolve()).as_posix()
