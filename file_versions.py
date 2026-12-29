"""Earlier states of a file (from 2.16.1): the copies work/place makes before every change, listed for one file, to look at and to go back to.

Nothing is stored for this. The copies lie where they always did: in the bin (one folder per change, with undo.json) and in the folder „backup“
of the data folder. They are only read because somebody asks for an earlier state, never as a source for anything else.
Going back is a change like any other: the present state is copied first, so that nothing is lost and one can go forward again.
"""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import cockpit as c
import file_history
import neu

TEXT = (".md", ".txt")
LIMIT = 40
STAMP = re.compile(r"^(\d{8})-(\d{6})(?:-\d+)?_(.+)$")
TALK = re.compile(r"(?m)^aufnahme: (g-\d{8}-\d{6})\s*$")


def _digest(b):
    return hashlib.sha1(b.lstrip(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")).hexdigest()


def _talk(b):
    """The recording a note belongs to. It stays the same when the note moves into another project, its path does not."""
    m = TALK.search(b[:1500].decode("utf-8", "ignore").replace("\r", ""))
    return m.group(1) if m else ""


def _bin(vault, cfg, rel, name):
    base = vault / neu.trash_rel(cfg)
    for d in base.iterdir() if base.is_dir() else ():
        try:
            rec = json.loads((d / "undo.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for x in rec.get("copies") or []:
            if isinstance(x, dict) and Path(str(x.get("path"))).name == name and (d / str(x.get("file"))).is_file():
                yield {"id": "bin/%s/%s" % (d.name, x["file"]), "file": d / x["file"], "same": x["path"] == rel, "when": str(rec.get("when") or "")[:19],
                       "label": str(rec.get("auftrag") or "").strip() or str(rec.get("label") or ""), "ai": bool(rec.get("auftrag"))}


def _backup(vault, rel, name):
    own = c.backup_name(rel)
    for f in c.BACKUP_DIR.iterdir() if c.BACKUP_DIR.is_dir() else ():
        m = STAMP.match(f.name)
        if m and (m.group(3) == own or m.group(3).endswith("__" + name)) and f.is_file():
            d, t = m.group(1), m.group(2)
            yield {"id": "backup/" + f.name, "file": f, "same": m.group(3) == own, "label": "", "ai": False,
                   "when": "%s-%s-%sT%s:%s:%s" % (d[:4], d[4:6], d[6:], t[:2], t[2:4], t[4:])}


def _at(when):
    try:
        return dt.datetime.fromisoformat(when).timestamp()
    except ValueError:
        return 0.0


def _found(vault, cfg, rel):
    f = c_file(vault, rel)
    now = f.read_bytes()
    talk = _talk(now) if f.suffix.lower() == ".md" else ""
    seen, out = {_digest(now)}, []
    found = list(_bin(vault, cfg, rel, f.name)) + list(_backup(vault, rel, f.name))
    for old, until in file_history.former(file_history.log_tail(vault), rel):          # copies from before it was moved or renamed
        name = Path(old).name
        found += [v for v in list(_bin(vault, cfg, old, name)) + list(_backup(vault, old, name)) if v["same"] and _at(v["when"]) <= until]
    for v in sorted(found, key=lambda v: (v["when"], v["same"]), reverse=True):
        try:
            b = v["file"].read_bytes()
        except OSError:
            continue
        if not v["same"] and not (talk and _talk(b) == talk):
            continue
        if _digest(b) in seen:                      # the same state twice, or the present one
            continue
        seen.add(_digest(b))
        out.append(v)
        if len(out) >= LIMIT:
            break
    return f, out


def c_file(vault, rel):
    if not isinstance(rel, str) or not rel or ".." in Path(rel).parts:
        raise c.Conflict("Pfad nicht erlaubt")
    f = vault / rel
    if not c.inside(vault, f) or not f.is_file():
        raise c.Conflict("Datei nicht gefunden: " + str(rel))
    return f


def versions(vault, cfg, rel):
    """[{id, when, label, ai}], the newest first. when: until then the file looked like this."""
    f, L = _found(vault, cfg, rel)
    return {"rel": rel, "text": f.suffix.lower() in TEXT, "items": [{k: v[k] for k in ("id", "when", "label", "ai")} for v in L]}


def one(vault, cfg, rel, vid):
    """Only copies of this very file can be asked for."""
    v = next((v for v in _found(vault, cfg, rel)[1] if v["id"] == vid), None)
    if not v:
        raise c.Conflict("Diesen Stand gibt es nicht mehr.")
    return v


def text(vault, cfg, rel, vid):
    if Path(rel).suffix.lower() not in TEXT:
        raise c.Conflict("Diese Datei lässt sich hier nicht als Text ansehen.")
    return one(vault, cfg, rel, vid)["file"].read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n")


def replace(vault, cfg, rel, vid):
    """Word and PowerPoint files, .txt: copy of the present state into the bin, then the earlier one in its place. Notes go through note_save()."""
    f, b = c_file(vault, rel), one(vault, cfg, rel, vid)["file"].read_bytes()
    with c._write_lock:
        folder = neu._trash_dir(vault, cfg, "Früherer Stand " + f.stem)
        copy = neu._keep_copy(vault, folder, rel)
        tmp = f.with_name(f.name + ".cockpit-tmp")
        tmp.write_bytes(b)
        try:
            c.safe_replace(tmp, f)
        finally:
            tmp.unlink(missing_ok=True)
        after = neu.file_hash(f)
    neu._write_record(folder, {"action": "ki-datei", "label": "Früherer Stand: " + f.name, "when": dt.datetime.now().isoformat(timespec="seconds"), "changes": [], "skipped": [],
                               "copies": [{"file": copy, "path": rel}], "restore": [{"file": copy, "path": rel, "after": after}], "undone": None, "error": None})
