"""Where a file lies: folders of the vault, places a file may go to, a first guess and the move itself.
A file lies in exactly one place. Lists, the daily note and the project only link to it."""
import os
import re
import sqlite3
from pathlib import Path

import aufgaben
import cockpit as c
import conversation
import einsortieren
import vorlagen

HIDDEN = {"node_modules", "__pycache__"}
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


def relink(vault, moved, projects):
    """Links in the daily notes and project notes follow the files. moved: {old path: new path}. Returns the notes that changed."""
    moved = {a: b for a, b in moved.items() if a != b}
    if not moved:
        return []
    forms = [(o + a + e, o + b + e) for old, new in moved.items() for a, b in ((old, new), (old[:-3], new[:-3])) if old.endswith(".md") or a == old
             for o, ends in (("[[", ("]]", "|", "#")), ("`", ("`",))) for e in ends]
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
