"""Workplace (ab 1.9.0): ein Arbeitsplatz je Projekt.

Kunde › Projekt › Termine › Notizen in einer Logik:
- Kunde   = Ordner auf erster Ebene im Projekte-Ordner (z. B. „Stadt Musterstadt“).
- Projekt = Unterordner mit Hauptnotiz „! <Projekt>.md“ (Frontmatter status, kontakte, tags).
- Personen eines Kunden stehen in `Institutionen.md` (Tabelle „Personen“, Spalte Kürzel = Institution des Kunden).
  Wer bei einem Kunden ausdrücklich nicht auftauchen soll, steht in der Tabelle „Nicht zuordnen“.
- Termine kommen aus dem Kalender und sind über Titel und Personen einem Projekt zugeordnet.
- Notizen: Gespräche/ und Artefakte/ im Projekt, dazu die Abschnitte der Daily Notes, die das Projekt nennen.

Alles bleibt als Markdown-Datei im Arbeitsordner und lässt sich ohne Obsidian im Cockpit anlegen, ändern und
löschen. Löschen heißt: in den Cockpit-Papierkorb verschieben, mit Protokoll und „Zurücknehmen“. Jede Änderung an
einer bestehenden Datei legt vorher eine Kopie in den Papierkorb (quellen._edit).
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import threading
import time
import traceback
from pathlib import Path

import cockpit as c
import daten
import kern as K
import neu
import note_highlights
import org_logos
import project_plan
import project_status as ps
import quellen
import tasks
import upgrade

INST_FILE = lambda: c.PATHS["cockpit"] + "/Institutionen.md"
BAD = re.compile(r'[\\/:*?"<>|#^\[\]]')
SKIP_DIRS = {".obsidian", ".git", ".trash", "__pycache__"}
TYPMAP = {"landkreis": "kommune", "stadt": "kommune", "gemeinde": "kommune", "kreis": "kommune", "region": "kommune",
          "landeshauptstadt": "kommune", "partner": "unternehmen", "verband": "verband"}


def clean_name(s, n=80):
    s = BAD.sub("", str(s or "")).strip().strip(".")
    return re.sub(r"\s+", " ", s)[:n].strip()


def projects():
    return c.LAST.get("projects") or []


def project(name):
    p = next((x for x in projects() if x["name"] == name), None)
    if not p and c.WORKPLACE and c.LAST.get("ix"):      # gerade umbenannt, das offene Fenster kennt noch den alten Namen
        hit = c.LAST["ix"].find(name, "projekt")
        p = hit and next((x for x in projects() if x["path"] == hit["rel"]), None)
    if not p:
        n = hiess(name, "projekt")
        p = n and next((x for x in projects() if x["name"] == n), None)
    if not p:
        raise c.Conflict("Projekt nicht gefunden: %s" % name)
    return p


def hiess(name, typ):
    """Ein offenes Fenster kennt noch einen früheren Namen: heutiger Name laut Protokoll der Datenbank, sonst ""."""
    vault = c.LAST.get("vault")
    try:
        k = kern_of(Path(vault)) if vault and c.WORKPLACE and name else None
        if not k:
            return ""
        with k:
            return k.hiess(name, typ)
    except Exception as ex:
        print("Früherer Name:", ex)
        return ""


def kunde_base(name):
    return re.sub(r"\s*\(.*?\)", "", name or "").strip()


# ======================================================================= Lesen: Dateien, Notizen, Daily-Abschnitte
def files_tree(vault: Path, pdir: str, limit=400):
    root = vault / pdir
    out = []
    if not root.is_dir():
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
        rel_dir = Path(dirpath).relative_to(root)
        depth = 0 if str(rel_dir) == "." else len(rel_dir.parts)
        if depth > 4:
            dirnames[:] = []
            continue
        for d in dirnames:
            out.append({"rel": (Path(pdir) / rel_dir / d).as_posix(), "name": d, "dir": True, "depth": depth})
        for fn in sorted(filenames, key=str.lower):
            if fn.startswith(".") or fn.endswith(".cockpit-tmp"):
                continue
            f = Path(dirpath) / fn
            try:
                st = f.stat()
            except OSError:
                continue
            out.append({"rel": (Path(pdir) / rel_dir / fn).as_posix(), "name": fn, "dir": False, "depth": depth,
                        "ext": f.suffix.lower().lstrip("."), "mtime": dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"),
                        "size": st.st_size})
        if len(out) > limit:
            break
    # Ordner vor Dateien je Ebene, Reihenfolge wie im Explorer
    return sorted(out[:limit], key=lambda e: (e["rel"].rsplit("/", 1)[0].lower() if not e["dir"] else e["rel"].lower(), not e["dir"], e["name"].lower()))


def doc_list(vault, rel):
    """Dokumentliste im Editor: alle Dateien des Projekts, zu dem die Datei gehört, neueste zuerst. Ohne Projekt bleibt die Liste leer."""
    p = next((x for x in sorted(projects(), key=lambda x: len(x["dir"]), reverse=True) if x.get("is_dir") and rel.startswith(x["dir"] + "/")), None)
    if not p:
        if not rel.startswith("Gespräche/"):
            return {"projekt": "", "docs": []}
        T = files_tree(vault, "Gespräche")          # Gespräche ohne Projekt, mit dem, was daraus entstanden ist
        L = sorted((f for f in T if not f["dir"]), key=lambda f: f["mtime"], reverse=True)
        return {"projekt": "", "folder": "Gespräche", "dir": "Gespräche", "path": "", "dirs": [f["rel"] for f in T if f["dir"]],
                "docs": [{k: f[k] for k in ("rel", "name", "ext", "mtime")} for f in L]}
    T = files_tree(vault, p["dir"])
    L = sorted((f for f in T if not f["dir"]), key=lambda f: f["mtime"], reverse=True)
    return {"projekt": p["name"], "kunde": p.get("kunde") or "", "dir": p["dir"], "path": p["path"],
            "dirs": [f["rel"] for f in T if f["dir"]],
            "docs": [{k: f[k] for k in ("rel", "name", "ext", "mtime")} for f in L]}


def notes_of(vault: Path, pdir: str):
    out = []
    for sub, kind in (("Gespräche", "gespraech"), ("Artefakte", "artefakt")):
        d = vault / pdir / sub
        if not d.is_dir():
            continue
        for f in d.glob("*.md"):
            m = c.DATE_IN_NAME.match(f.name)
            out.append({"rel": f.relative_to(vault).as_posix(), "title": re.sub(r"^\d{4}-\d{2}-\d{2}\s*[–-]?\s*", "", f.stem) or f.stem,
                        "date": m.group(1) if m else dt.date.fromtimestamp(f.stat().st_mtime).isoformat(), "kind": kind,
                        "mtime": f.stat().st_mtime})
    out.sort(key=lambda n: (n["date"], n["mtime"]), reverse=True)
    return out[:60]


_UPDATED = re.compile(r"\s*\(aktualisiert[^)]*\)\s*$", re.I)


def _named(vault, rel, kind, **more):
    """One line of the list of notes. The day comes from the name of the file, otherwise from the day of its last change."""
    f = vault / rel
    m, at = c.DATE_IN_NAME.match(f.name), f.stat().st_mtime
    return {"rel": rel, "title": re.sub(r"^\d{4}-\d{2}-\d{2}\s*[–-]?\s*", "", f.stem) or f.stem, "date": m.group(1) if m else dt.date.fromtimestamp(at).isoformat(), "kind": kind, "mtime": at} | more


def related_notes(vault: Path, p, every=None):
    """Notes about a project that lie elsewhere: conversations and notes its main note or the note itself points to, and preparations of its appointments.
    Only pointers, the files stay where they are. home: the project a note belongs to. Notes of private projects stay out."""
    every, out, used = every if every is not None else projects(), {}, {p.get("path")}
    homes = sorted(((x["dir"], x) for x in every if x.get("is_dir") and x["name"] != p["name"]), key=lambda x: -len(x[0]))
    own, ix = (p["dir"] + "/" if p.get("is_dir") else None), c.LAST.get("ix") if c.WORKPLACE else None

    def take(rel, kind, **more):
        if rel in used or own and rel.startswith(own) or not c.inside(vault, vault / rel):
            return
        used.add(rel)
        home = next((x for d, x in homes if rel.startswith(d + "/")), None)
        if home and label_of(vault, home["path"]) == "privat" and label_of(vault, p["path"]) != "privat":
            return
        try:
            out[rel] = _named(vault, rel, kind, home=home["name"] if home else "", **more)
        except OSError:
            pass

    note = c.read(vault / p["path"]) if p.get("path") else ""
    links = {m.group(1).strip().lstrip("/").removesuffix(".md") for m in c.WIKI_RE.finditer(note)}
    if links:
        talks = {}
        for _, x in homes:
            for n in notes_of(vault, x["dir"]):
                talks.setdefault(n["rel"].removesuffix(".md"), n)
        names = {}
        for rel in talks:
            names.setdefault(Path(rel).name, []).append(rel)
        for l in sorted(links):
            hit = l if l in talks else (names.get(l) or [""])[0] if len(names.get(l) or []) == 1 else ""
            if hit:
                take(hit + ".md", talks[hit]["kind"])
    pi = ix.find(p["name"], "projekt") if ix else None
    for rel, it in ix.items.items() if pi else ():
        if it["typ"] in ("gespraech", "notiz") and it.get("projekt") == pi["rel"]:
            take(rel, "gespraech" if it["typ"] == "gespraech" else "artefakt")
    names, preps = {str(x).casefold() for x in (p["name"], p.get("title")) if x}, {}
    for f in (vault / c.PATHS["cockpit"] / "Briefings").rglob("*.md"):
        fm = c.frontmatter(c.read(f)[:3000])[0] or {}
        said = re.sub(r"^\[\[|\]\]$", "", str(fm.get("projekt") or "").strip().strip("\"'")).split("|")[0].split("/")[-1].lstrip("! ").casefold()
        if said and said in names:
            preps.setdefault((f.parent, _UPDATED.sub("", f.stem)), []).append(f)
    for L in preps.values():                 # an updated preparation replaces the one before
        take(max(L, key=lambda f: f.stat().st_mtime).relative_to(vault).as_posix(), "prep")
    return sorted(out.values(), key=lambda n: (n["date"], n["mtime"]), reverse=True)


def sections_of(ix, rel):
    """Sections of the daily notes about a project, the latest first."""
    return ix.sections_about(rel)


def _mention_rx(p):
    keys = {p["name"]}
    if p.get("title") and len(p["title"]) > 6:
        keys.add(p["title"])
    keys = [k for k in keys if len(k) >= 4]
    return re.compile("|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True)), re.I) if keys else None


def daily_sections(p, limit=12):
    """Abschnitte der Daily Notes, die das Projekt verlinken oder nennen. Personen nur, wenn sie im Abschnitt stehen."""
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    if ix:
        pi = ix.find(p["name"], "projekt")
        if not pi:
            return []
        out = []
        for sc in sections_of(ix, pi["rel"])[:limit]:
            pts = [c.clean_md(re.sub(r"^([-*>]|\d+\.)\s+", "", t))[:260] for t in sc["text"] if not re.match(r"^[-*]\s+\[.\]", t)]
            out.append({"date": sc["datum"], "path": sc["daily"], "h": sc["h"][:100], "p": pts if len(pts) <= 6 else pts[:3] + pts[-3:],
                        "own": sc["projekt"] == pi["rel"], "people": [ix.items[x]["name"] for x in sc["there"]]})
        return out
    rx = _mention_rx(p)
    out = []
    for x in sorted(c.LAST.get("days") or [], key=lambda y: y["date"], reverse=True):
        body = x.get("_body") or ""
        if p["dir"] not in body and not (rx and rx.search(body)):
            continue
        for head, lines in neu._sections(body):
            txt = head + "\n" + "\n".join(lines)
            if p["dir"] not in txt and not (rx and rx.search(txt)):
                continue
            pts = []
            for l in lines:
                t = l.strip()
                if not t or t.startswith(("|", "<!--", "---", "```")) or re.match(r"^[-*]\s+\[[ xX]\]", t):
                    continue
                t2 = c.clean_md(re.sub(r"^([-*>]|\d+\.)\s+", "", t)).strip()
                if len(t2) >= 3:
                    pts.append(t2[:260])
            out.append({"date": x["date"], "path": x["path"], "h": head[:100], "p": pts if len(pts) <= 6 else pts[:3] + pts[-3:],
                        "people": section_people(x.get("kontakte") or [], txt)})
            if len(out) >= limit:
                return out
    return out


def highlights(vault, p, secs, notes, today):
    """What the latest notes say about the project, see note_highlights."""
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    pi, rx = ix.find(p["name"], "projekt") if ix else None, _mention_rx(p)
    if pi:          # every name sections_about knows the project by, also its folder in a link
        names = [pi["name"], Path(pi["rel"]).stem.lstrip("! ")] + pi["alias"] + re.findall(r"\(([A-ZÄÖÜ][A-ZÄÖÜ0-9]{2,})\)", pi["name"])
        rx = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(re.escape(n) for n in sorted({n for n in names if len(n) > 1}, key=len, reverse=True)) + ("|" + re.escape(p["dir"] + "/") if p.get("is_dir") else ""))
    parts = [{"date": s["datum"], "rel": s["daily"], "title": s["h"][:100], "lines": s["text"], "own": s["projekt"] == pi["rel"] or bool(rx.search(" ".join(s["heads"])))} for s in sections_of(ix, pi["rel"])] if pi else \
            [{"date": s["date"], "rel": s["path"], "title": s["h"], "lines": s["p"], "own": True} for s in secs]
    return note_highlights.collect(vault, parts, notes, today.isoformat(), rx)


def section_people(kontakte, txt, me=()):
    """Nur Personen, deren voller Name oder Nachname im Abschnitt steht (Vornamen allein reichen nicht).
    So landen die vielen Namen eines Messetags nicht bei jedem Kunden, der an dem Tag vorkommt."""
    out = []
    for n in kontakte:
        n = n.strip()
        if not n or n.lower() in me:
            continue
        parts = re.sub(r"\(.*?\)", "", n).split()
        last = parts[-1] if len(parts) > 1 else ""
        if re.search(r"(?<![\wäöüß])" + re.escape(n) + r"(?![\wäöüß])", txt) or \
                (len(last) >= 4 and re.search(r"(?<![\wäöüß])" + re.escape(last) + r"(?![\wäöüß])", txt)):
            out.append(n)
    return out


# ======================================================================= Personen
def _inst_load(vault: Path):
    text = c.read(vault / INST_FILE())
    if not text:
        return {"inst": {}, "people": {}, "exclude": set()}
    d = c.load_institutions(vault)
    _, body = c.frontmatter(text)
    excl = set()
    for row in c.md_table(body, "Nicht zuordnen"):
        if len(row) >= 2 and row[0]:
            excl.add((row[0].strip(), row[1].strip()))
    d["exclude"] = excl
    return d


def kunde_codes(kunde, insts):
    """Institutionskürzel eines Kunden: aus der Projekte-Spalte oder über den Namen."""
    base = kunde_base(kunde).lower()
    pn = {p["name"] for p in projects() if p.get("kunde") == kunde}
    out = []
    for k, i in (insts.get("inst") or {}).items():
        nm = (i.get("name") or "").lower()
        if set(i.get("projects") or []) & pn or (base and (base in nm or nm.endswith(base))):
            out.append(k)
    return out


def kunde_people(vault: Path, kunde, me=()):
    """Personen eines Kunden in drei Gruppen: fest zugeordnet, im Projekt beteiligt, Vorschläge aus Notizen."""
    insts = _inst_load(vault)
    codes = set(kunde_codes(kunde, insts))
    excl = {n for n, k in insts["exclude"] if k == kunde}
    me = {x.lower() for x in me}
    P = [p for p in projects() if p.get("kunde") == kunde]
    pn = {p["name"] for p in P}
    people = insts.get("people") or {}
    inst_name = lambda k: ((insts.get("inst") or {}).get(k) or {}).get("name") or k or ""
    out, seen = [], set()

    def add(name, src, proj=""):
        name = name.strip()
        if not name or name in seen or name.lower() in me or name in excl:
            return
        seen.add(name)
        meta = people.get(name) or {}
        out.append({"name": name, "funktion": meta.get("funktion", ""), "inst": inst_name(meta.get("k")), "k": meta.get("k") or "",
                    "src": src, "project": proj, "known": name in people,
                    "roles": [r["role"] for r in meta.get("roles", []) if r.get("role") and (not r.get("project") or r["project"] in pn)][:2]})
    for name, meta in people.items():
        if meta.get("k") and meta["k"] in codes:
            add(name, "kunde")
    for p in P:
        for n in p.get("kontakte") or []:
            add(n, "projekt", p["name"])
    for ct in c.LAST.get("contacts") or []:
        hit = set(ct.get("solid_projects") or []) & pn
        if hit:
            add(ct["name"], "projekt", sorted(hit)[0])
    sug = {}
    for p in P:
        for s in daily_sections(p, 20):
            for n in s["people"]:
                sug[n] = sug.get(n, 0) + 1
    for n, _ in sorted(sug.items(), key=lambda z: -z[1])[:12]:
        add(n, "vorschlag")
    return {"people": out, "codes": sorted(codes), "excluded": sorted(excl)}


def _table_bounds(lines, heading):
    """Zeilen der Tabelle unter „## heading“: (Kopfzeilen-Index, letzte Tabellenzeile, [(idx, zellen)])."""
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s+" + re.escape(heading) + r"\s*$", l.strip())), None)
    if start is None:
        return None
    head, last, rows = None, None, []
    for i in range(start + 1, len(lines)):
        s = lines[i].strip()
        if s.startswith("## "):
            break
        if s.startswith("|"):
            if head is None:
                head = i
            elif not re.match(r"^\|\s*:?-", s):
                rows.append((i, c.split_row(s)))
            last = i
        elif head is not None and s:
            break
    return {"start": start, "head": head, "last": last, "rows": rows}


def _row(cells):
    return "| " + " | ".join(quellen._cell(x) for x in cells) + " |"


INST_TEMPLATE = """---
typ: register
---

# Institutionen und Rollen

Personen und Organisationen, mit denen du arbeitest. Das Cockpit pflegt diese Datei, wenn du bei einem Kunden
Personen hinzufügst oder entfernst.

## Institutionen

| Kürzel | Name | Typ | Projekte |
| ------ | ---- | --- | -------- |

## Personen

| Person | Kürzel | Funktion | Rollen |
| ------ | ------ | -------- | ------ |
"""


def _ensure_inst_file(vault: Path):
    f = vault / INST_FILE()
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        c.write_text(f, INST_TEMPLATE, False)


def _ensure_table(lines, heading, header):
    b = _table_bounds(lines, heading)
    if b and b["head"] is not None:
        return lines
    if b is None:
        lines = lines + ["", "## " + heading, ""]
        idx = len(lines)
    else:
        idx = b["start"] + 1
        lines = lines[:idx] + [""] + lines[idx:]
        idx += 1
    return lines[:idx] + [_row(header), "| " + " | ".join("---" for _ in header) + " |"] + lines[idx:]


def _new_code(kunde, used):
    base = kunde_base(kunde)
    words = [w for w in re.split(r"[\s/-]+", base) if w and w[0].isalpha()]
    cand = "".join(w[:2] for w in words[:3]).upper() or "KD"
    code, n = cand, 2
    while code in used:
        code, n = "%s%d" % (cand, n), n + 1
    return code


def _kunde_typ(kunde):
    m = re.search(r"\((.*?)\)", kunde or "")
    w = (m.group(1) if m else (kunde or "").split()[0] if kunde else "").lower()
    return next((v for k, v in TYPMAP.items() if w.startswith(k)), "sonstige")


def person_add(vault: Path, cfg, kunde, name, funktion="", project=""):
    if c.WORKPLACE:
        return wp_person_add(vault, cfg, kunde, name, funktion, project)
    """Person dem Kunden fest zuordnen (Institutionen.md) oder, mit project, nur als Kontakt ins Projekt."""
    name = clean_name(name, 60)
    if len(name) < 3:
        raise c.Conflict("Bitte einen Namen eintragen")
    if project:
        p = project_(project)
        kont = list(p.get("kontakte") or [])
        if name not in kont:
            fm_set_list(vault, cfg, p["path"], "kontakte", kont + [name], "Kontakt ins Projekt: " + name)
        _unexclude(vault, cfg, name, kunde)
        return {"ok": True}
    _ensure_inst_file(vault)
    insts = _inst_load(vault)
    codes = kunde_codes(kunde, insts)
    pn = [p["name"] for p in projects() if p.get("kunde") == kunde]

    def fn(lines):
        nonlocal codes
        lines = _ensure_table(lines, "Institutionen", ["Kürzel", "Name", "Typ", "Projekte"])
        lines = _ensure_table(lines, "Personen", ["Person", "Kürzel", "Funktion", "Rollen"])
        if not codes:
            b = _table_bounds(lines, "Institutionen")
            code = _new_code(kunde, {r[1][0] for r in b["rows"] if r[1]})
            lines.insert(b["last"] + 1, _row([code, kunde_base(kunde), _kunde_typ(kunde), ", ".join(pn)]))
            codes = [code]
        b = _table_bounds(lines, "Personen")
        hit = next(((i, r) for i, r in b["rows"] if r and r[0] == name), None)
        if hit:
            i, r = hit
            r = (r + ["", "", "", ""])[:max(4, len(r))]
            r[1] = codes[0]
            if funktion:
                r[2] = funktion
            lines[i] = _row(r)
        else:
            lines.insert(b["last"] + 1, _row([name, codes[0], funktion, ""]))
        return _nl(_drop_exclusion(lines, name, kunde))
    return quellen._edit(vault, cfg, INST_FILE(), "Person zugeordnet: %s → %s" % (name, kunde_base(kunde)), fn)


def person_edit(vault: Path, cfg, name, funktion, kunde=""):
    if c.WORKPLACE:
        return wp_person_edit(vault, cfg, name, funktion, kunde)
    _ensure_inst_file(vault)

    def fn(lines):
        lines = _ensure_table(lines, "Personen", ["Person", "Kürzel", "Funktion", "Rollen"])
        b = _table_bounds(lines, "Personen")
        hit = next(((i, r) for i, r in b["rows"] if r and r[0] == name), None)
        if hit:
            i, r = hit
            r = (r + ["", "", "", ""])[:max(4, len(r))]
            r[2] = funktion
            lines[i] = _row(r)
        else:
            lines.insert(b["last"] + 1, _row([name, "", funktion, ""]))
        return lines
    return quellen._edit(vault, cfg, INST_FILE(), "Funktion geändert: " + name, fn)


def person_remove(vault: Path, cfg, kunde, name, project=""):
    if c.WORKPLACE:
        return wp_person_remove(vault, cfg, kunde, name, project)
    """Person beim Kunden (und optional im Projekt) entfernen. Sie bleibt in der Personenliste, nur die Zuordnung geht.
    Damit sie nicht über Notizen wieder vorgeschlagen wird, kommt sie in „Nicht zuordnen“."""
    if project:
        p = project_(project)
        kont = [k for k in p.get("kontakte") or [] if k.strip() != name]
        if kont != list(p.get("kontakte") or []):
            fm_set_list(vault, cfg, p["path"], "kontakte", kont, "Kontakt aus Projekt entfernt: " + name)
    _ensure_inst_file(vault)
    codes = set(kunde_codes(kunde, _inst_load(vault)))

    def fn(lines):
        lines = _ensure_table(lines, "Personen", ["Person", "Kürzel", "Funktion", "Rollen"])
        b = _table_bounds(lines, "Personen")
        for i, r in b["rows"]:
            if r and r[0] == name and len(r) > 1 and r[1] in codes:
                r = list(r)
                r[1] = ""
                lines[i] = _row(r)
        lines = _ensure_table(lines, "Nicht zuordnen", ["Person", "Kunde"])
        b = _table_bounds(lines, "Nicht zuordnen")
        if not any(r[:2] == [name, kunde] for _, r in b["rows"]):
            lines.insert(b["last"] + 1, _row([name, kunde]))
        return _nl(lines)
    return quellen._edit(vault, cfg, INST_FILE(), "Person entfernt: %s bei %s" % (name, kunde_base(kunde)), fn)


def _nl(lines):
    return lines if lines and lines[-1] == "" else lines + [""]


def _drop_exclusion(lines, name, kunde):
    b = _table_bounds(lines, "Nicht zuordnen")
    if not b:
        return lines
    drop = {i for i, r in b["rows"] if r[:2] == [name, kunde]}
    return [l for i, l in enumerate(lines) if i not in drop]


def _unexclude(vault, cfg, name, kunde):
    if (name, kunde) in _inst_load(vault)["exclude"]:
        quellen._edit(vault, cfg, INST_FILE(), "Person wieder zugelassen: " + name, lambda L: _drop_exclusion(L, name, kunde))


# ======================================================================= Frontmatter und Abschnitte bearbeiten
def _fm_range(lines):
    if not lines or lines[0].lstrip("\ufeff").strip() != "---":
        return None
    for i in range(1, min(len(lines), 200)):
        if lines[i].strip() == "---":
            return 1, i
    return None


def fm_set(lines, key, value_line):
    """Setzt eine Frontmatter-Zeile „key: …“ (inkl. eingerückter Folgezeilen). Legt Frontmatter an, wenn es fehlt."""
    r = _fm_range(lines)
    if r is None:
        return ["---", value_line, "---"] + lines
    a, b = r
    for i in range(a, b):
        if re.match(r"^" + re.escape(key) + r"\s*:", lines[i]):
            j = i + 1
            while j < b and re.match(r"^\s+(-|\S)", lines[j]) and not re.match(r"^[A-Za-zÄÖÜäöüß_][\wÄÖÜäöüß-]*\s*:", lines[j]):
                j += 1
            return lines[:i] + [value_line] + lines[j:]
    return lines[:b] + [value_line] + lines[b:]


def fm_set_list(vault, cfg, rel, key, items, label):
    v = "%s: [%s]" % (key, ", ".join(x.replace(",", " ").strip() for x in items if x.strip()))
    return quellen._edit(vault, cfg, rel, label, lambda L: fm_set(L, key, v))


def section_range(lines, heading):
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s+" + re.escape(heading) + r"\s*$", l.strip(), re.I)), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^#{1,2}\s", lines[i])), len(lines))
    return start, end


TASK_LINE = re.compile(r"^\s*[-*]\s+\[.\]\s")

LINK_LINE = re.compile(r"^\s*[-*]\s+\[([^\]]+)\]\((https?://[^)\s]+)\)\s*$")


def links_of(text):
    """Webadressen aus dem Abschnitt „## Links“ der Projektnotiz."""
    lines = (text or "").replace("\r", "").split("\n")
    r = section_range(lines, "Links")
    if not r:
        return []
    out = []
    for l in lines[r[0] + 1:r[1]]:
        m = LINK_LINE.match(l)
        if m:
            out.append({"t": m.group(1).strip(), "url": m.group(2)})
    return out[:40]


def link_add(vault, cfg, rel, title, url):
    """Webadresse als „- [Titel](Adresse)“ unter „## Links“ in die Projektnotiz (vorher Kopie in den Papierkorb)."""
    url = str(url or "").strip().replace("(", "%28").replace(")", "%29")       # eine Klammer beendet den Verweis in der Notiz
    if re.match(r"^[^\s/:]+\.[^\s/:]{2,}(?:[/:?#]\S*)?$", url):                    # ohne „https://“ davor
        url = "https://" + url
    if not re.match(r"^https?://\S+$", url):
        raise c.Conflict("Bitte eine Webadresse mit http:// oder https:// angeben.")
    title = re.sub(r"[\[\]\n\r]+", " ", str(title or "")).strip() or re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
    line = "- [%s](%s)" % (title, url)

    def fn(lines):
        r = section_range(lines, "Links")
        if r:
            at = r[1]
            while at > r[0] + 1 and not lines[at - 1].strip():
                at -= 1
            return lines[:at] + [line] + lines[at:]
        return _nl(lines) + ([""] if lines and lines[-1].strip() else []) + ["## Links", "", line, ""]
    return quellen._edit(vault, cfg, rel, "Webadresse gespeichert", fn)


def search(vault: Path, pdir, q, limit=80):
    """Volltext im Projektordner: Dateinamen und Text in .md/.txt/.csv. Nur lesen."""
    q = str(q or "").strip().lower()
    root = (vault / pdir).resolve()
    if len(q) < 2 or not root.is_dir():
        return {"hits": [], "q": q}
    try:
        root.relative_to(vault.resolve())
    except ValueError:
        raise c.Conflict("Ordner liegt nicht im Arbeitsbereich.")
    hits = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
        for fn_ in sorted(filenames, key=str.lower):
            if fn_.startswith("."):
                continue
            f = Path(dirpath) / fn_
            rel = f.relative_to(vault.resolve()).as_posix()
            if q in fn_.lower():
                hits.append({"rel": rel, "name": fn_, "line": 0, "text": "Dateiname"})
            if f.suffix.lower() in (".md", ".txt", ".csv"):
                try:
                    if f.stat().st_size > 2_000_000:
                        continue
                    for i, l in enumerate(f.read_text(encoding="utf-8", errors="replace").split("\n")):
                        if q in l.lower():
                            hits.append({"rel": rel, "name": fn_, "line": i + 1, "text": l.strip()[:200]})
                            if len(hits) >= limit:
                                break
                except OSError:
                    continue
            if len(hits) >= limit:
                return {"hits": hits, "q": q, "more": True}
    return {"hits": hits, "q": q}


def _body_start(lines):
    """Erste Zeile nach dem Frontmatter."""
    if lines and lines[0].lstrip("\ufeff").strip() == "---":
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if end is not None:
            return end + 1
    return 0


def read_pin(text):
    lines = text.replace("\r\n", "\n").split("\n")
    r = section_range(lines, "Pinnwand")
    out = {"ziel": "", "kern": "", "notiz": ""}
    if not r:
        return out
    rest = []
    for l in lines[r[0] + 1:r[1]]:
        m = re.match(r"^\s*[-*]\s*\**(Ziel|Kernbotschaft)\**\s*:\s*(.*)$", l, re.I)
        if m:
            out["ziel" if m.group(1).lower() == "ziel" else "kern"] = m.group(2).strip()
        elif l.strip() and not TASK_LINE.match(l):
            rest.append(re.sub(r"^\s*[-*]\s*\**Merkzettel\**\s*:\s*", "", l).strip())
    out["notiz"] = "\n".join(rest).strip()
    return out


def set_pin(lines, ziel, kern, notiz):
    """Zeilen einer Projektnotiz mit neuer Pinnwand."""
    block = ["## Pinnwand", ""]
    if ziel.strip():
        block.append("- Ziel: " + ziel.strip().replace("\n", " "))
    if kern.strip():
        block.append("- Kernbotschaft: " + kern.strip().replace("\n", " "))
    if notiz.strip():
        block += [""] + notiz.strip().split("\n")
    block.append("")
    r = section_range(lines, "Pinnwand")
    if r:
        # Aufgaben, die (z. B. von Hand) in der Pinnwand stehen, bleiben erhalten
        keep = [l for l in lines[r[0] + 1:r[1]] if TASK_LINE.match(l)]
        return lines[:r[0]] + block + (keep + [""] if keep else []) + lines[r[1]:]
    # Neue Pinnwand vor den ersten Abschnitt (##) setzen, damit sie keinen fremden Text einschließt
    b0 = _body_start(lines)
    at = next((i for i in range(b0, len(lines)) if re.match(r"^##\s", lines[i])), None)
    if at is None:
        return _nl(lines) + ([""] if lines and lines[-1].strip() else []) + block
    return lines[:at] + block + lines[at:]


def pin_save(vault, cfg, rel, ziel, kern, notiz):
    return quellen._edit(vault, cfg, rel, "Pinnwand geändert", lambda lines: set_pin(lines, ziel, kern, notiz))


def pin_of(vault, name, text):
    """Pinnwand eines Projekts: Ziel und Stand aus der Datenbank, die Kernbotschaft steht nur in der Notiz. Ohne Datenbank alles aus der Notiz."""
    out = read_pin(text)
    if kern_on(vault):
        with kern_of(vault) as k:
            r = k.find(name, "projekt")[1]
            if r:
                out.update(ziel=project_plan.objective(k, r["id"]), notiz=project_plan.state(k, r["id"]))
    return out


# ======================================================================= Aufgaben
MARKS = re.compile(r"\s*(⏳|📅|✅|🛫)\s*\d{4}-\d{2}-\d{2}|\s+#archiv\b|\s*🆔\s*[A-Za-z0-9_-]+")


def task_add(vault, cfg, rel, text, due="", geplant=""):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = re.sub(r"\s*🆔\s*[\w-]*", "", re.sub(r"^[-*+]\s+(\[.\]\s*)?", "", text)).strip()      # aus einer Notiz kopierte Zeile: Kästchen und fremde Nummer weglassen
    if len(text) < 2:
        raise c.Conflict("Bitte eine Aufgabe eintragen")
    if due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
        raise c.Conflict("Datum ungültig")
    if kern_on(vault):
        import tasks_note
        return {"changed": True, "tid": kern_read(vault, lambda k: tasks_note.add_line(vault, cfg, k, rel, text, frist=due, geplant=geplant))}
    tid = c.new_tid()
    line = "- [ ] " + text + (" ⏳ " + geplant if geplant else "") + (" 📅 " + due if due else "") + " 🆔 " + tid
    r = quellen._edit(vault, cfg, rel, "Aufgabe hinzugefügt", lambda lines: put_task(lines, [line]))
    if isinstance(r, dict):
        r["tid"] = tid
    return r


def with_links(body, text):
    """Das Eingabefeld zeigt die Aufgabe ohne Zeichen. Verweise und Fettschrift, deren Wortlaut stehen blieb, kommen zurück,
    ebenso was das Feld gar nicht zeigt (#hold, ➕ Datum)."""
    fest = []           # fertige Stücke stehen als Platzhalter im Text, damit nichts zweimal ersetzt wird

    def halt(s):
        fest.append(s)
        return "\x00%d\x00" % (len(fest) - 1)
    auszeichnung = r"\[\[[^\]]+\]\]|\*\*[^*]+\*\*|`[^`]+`"
    text = re.sub(auszeichnung, lambda m: halt(m.group(0)), text.replace("\x00", ""))
    alt = [(c.clean_md(m.group(0)), m.group(0)) for m in re.finditer(auszeichnung, MARKS.sub("", body))]
    for sicht, roh in sorted(alt, key=lambda x: -len(x[0])):
        wort = re.compile(r"(?<!\w)%s(?!\w)" % re.escape(sicht))
        if len(sicht) > 1 and roh not in fest and len(wort.findall(text)) == 1:
            text = wort.sub(lambda m: halt(roh), text)
    while "\x00" in text:
        text = re.sub(r"\x00(\d+)\x00", lambda m: fest[int(m.group(1))], text)
    for x in re.finditer(r"(?<!\S)#hold\b|➕\s*\d{4}-\d{2}-\d{2}", body):
        if x.group(0) not in text:
            text += " " + x.group(0)
    return text


def task_edit(vault, cfg, rel, line_no, raw, text, due=None):
    """text=None: Text unverändert lassen (Verweise und Formatierung bleiben), nur die Frist ändern."""
    if text is not None:
        text = re.sub(r"\s+", " ", str(text or "")).strip()
        if len(text) < 2:
            raise c.Conflict("Bitte einen Text eintragen")
    if due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(due)):
        raise c.Conflict("Datum bitte als JJJJ-MM-TT")

    def fn(lines):
        idx = neu._find(lines, int(line_no or 0), raw)
        if idx is None:
            raise c.Conflict("Die Aufgabe wurde inzwischen geändert. Bitte neu laden.")
        m = c.TASK_RE.match(lines[idx])
        if not m:
            raise c.Conflict("Keine Aufgabe")
        body = m.group(4)
        marks = "".join(x.group(0) for x in MARKS.finditer(body))
        keep = MARKS.sub("", body).rstrip() if text is None else with_links(body, text)
        if due is not None:
            marks = re.sub(r"\s*📅\s*\d{4}-\d{2}-\d{2}", "", marks) + ((" 📅 " + due) if due else "")
        tid = re.search(r"\s*🆔\s*[A-Za-z0-9_-]+", marks)
        if tid:     # die ID bleibt am Zeilenende
            marks = marks.replace(tid.group(0), "") + tid.group(0)
        lines[idx] = m.group(1) + m.group(2) + m.group(3) + keep + marks
        return lines
    return quellen._edit(vault, cfg, rel, "Aufgabe geändert", fn)


def task_delete(vault, cfg, rel, line_no, raw, taken=()):
    """taken: Zeilen darunter (1 = die nächste), die mit der Aufgabe gehen."""
    raw = str(raw or "")
    if not c.TASK_RE.match(raw.strip("\r")):
        raise c.Conflict("Nur Aufgaben lassen sich so löschen.")

    def fn(lines):
        idx = neu._find(lines, int(line_no or 0), raw)
        if idx is not None and not c.TASK_RE.match(lines[idx]):
            idx = None
        if idx is None:
            raise c.Conflict("Die Aufgabe wurde inzwischen geändert. Bitte neu laden.")
        # Unteraufgaben bleiben erhalten: Sie rücken auf die Ebene der gelöschten Aufgabe, statt an der Zeile darüber zu hängen
        ein = lambda l: len(re.match(r"\s*", l.expandtabs(4)).group(0))
        tief, rest = ein(lines[idx]), lines[idx + 1:]
        n = 0
        while n < len(rest) and rest[n].strip() and ein(rest[n]) > tief:
            n += 1
        weg = ein(rest[0]) - tief if n else 0
        kinder = [(" " * max(tief, ein(l) - weg)) + l.strip() for i, l in enumerate(rest[:n], 1) if i not in taken]
        return lines[:idx] + kinder + rest[n:]
    return quellen._edit(vault, cfg, rel, "Aufgabe gelöscht: " + raw.strip()[:40], fn)


def put_task(lines, block):
    """Aufgabe (mit Unterzeilen) ans Ende des Abschnitts Aufgaben setzen, wie task_add."""
    r = section_range(lines, "Aufgaben") or section_range(lines, "Nächste Schritte") or section_range(lines, "Offene Punkte")
    if not r:
        lines = list(lines)
        while lines and not lines[-1].strip():
            lines.pop()
        return lines + ["", "## Aufgaben", ""] + block + [""]
    last = r[0]
    for i in range(r[0] + 1, r[1]):
        if c.TASK_RE.match(lines[i]):
            last = i
    if last == r[0]:
        return lines[:r[0] + 1] + [""] + block + lines[r[0] + 1:]
    tief = len(re.match(r"\s*", lines[last].expandtabs(4)).group(0))
    while last + 1 < r[1] and lines[last + 1].strip() and len(re.match(r"\s*", lines[last + 1].expandtabs(4)).group(0)) > tief:
        last += 1
    return lines[:last + 1] + block + lines[last + 1:]


# ======================================================================= Anlegen: Kunde, Projekt, Notiz
def kunde_new(vault, cfg, name, f=None):
    if c.WORKPLACE:
        return wp_kunde_new(vault, cfg, name, f if isinstance(f, dict) else None)
    name = clean_name(name)
    if len(name) < 2:
        raise c.Conflict("Bitte einen Namen eintragen")
    d = vault / c.PATHS["projects"] / name
    if d.exists():
        raise c.Conflict("Diesen Kunden gibt es schon")
    d.mkdir(parents=True)
    return {"ok": True, "kunde": name}


def _org_row(vault, name):
    """The organisation from the database under this or one of its other names, else None."""
    if name and kern_on(vault):
        try:
            with K.Kern(vault) as k:
                o = k.find(name, "organisation")[1]
                return dict(k.view("organisation", o)) if o else None
        except Exception:
            traceback.print_exc()
    return None


def org_is_own(vault, name):
    return str((_org_row(vault, name) or {}).get("art") or "").lower() == "intern"


def kunde_dir(vault, kunde):
    """Ordnername des Kunden unter dem Projektordner. Gibt es schon einen Ordner unter dem Namen oder einem
    Zweitnamen der Organisation (z. B. „Musterstadt (Stadt)“ für „Stadt Musterstadt“), wird dieser genommen."""
    base = vault / c.PATHS["projects"]
    o = _org_row(vault, kunde)
    for n in ([o["name"]] + K.as_list(o.get("alias")) if o else []) + [kunde]:
        if n and (base / clean_name(n)).is_dir():
            return clean_name(n)
    return clean_name(kunde)


def _wp_project_files(vault, kunde, name, ziel="", phase="Idee"):
    """Projektordner mit Notiz im Workplace anlegen (Artefakte, Gespräche, Dokumente). Gibt den relativen Pfad der Notiz.
    Im bisherigen Vault heißt die Notiz wie dort üblich „! Projektname.md“ und bekommt tags/status/date."""
    base = vault / c.PATHS["projects"]
    pd = base / kunde_dir(vault, kunde) / clean_name(name)
    if not c.inside(base, pd):
        raise c.Conflict("Pfad nicht erlaubt")
    if pd.exists():
        raise c.Conflict("Den Projektordner gibt es schon: " + pd.relative_to(vault).as_posix())
    vl = c.vault_layout()
    if os.name == "nt" and len(str(pd / ("! %s.md" % clean_name(name)))) > 250:      # Windows-Grenze: vorher sagen, statt einen leeren Ordner zu hinterlassen
        raise c.Conflict("Der Projektname ist zu lang für den Speicherort des Vaults. Bitte einen kürzeren Namen wählen.")
    for sub in ("", "Artefakte", "Gespräche", "Dokumente"):
        (pd / sub).mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    body = ["---"] + (["tags: [projekt]", "status: aktiv", "date: " + today] if vl else []) + \
           ["typ: projekt", 'kunde: "[[%s]]"' % kunde, "phase: " + phase, "beteiligte: []", "termin_erkennung: [%s]" % name, "---", "",
            "# " + name, "", "## Pinnwand", ""] + (["- Ziel: " + ziel.strip()] if ziel.strip() else []) + \
           ["", "## Was ist das?", "", "", "## Aufgaben", "", "", "## Logbuch", "", "- %s Projekt angelegt" % today, ""]
    main = pd / (("! %s.md" if vl else "%s.md") % clean_name(name))
    c.write_text(main, "\n".join(body), False)
    return main.relative_to(vault).as_posix()


_new_lock = threading.Lock()
_sync_lock = threading.RLock()          # siehe kern_sync


def project_new(vault, cfg, kunde, name, ziel=""):
    kunde_raw = re.sub(r"\s+", " ", str(kunde or "")).strip()[:120]     # Name wie in der Datenbank (Punkt am Ende bleibt, z. B. „e.V.“)
    kunde, name = clean_name(kunde), clean_name(K.trenn(name))
    if len(name) < 2:
        raise c.Conflict("Bitte einen Projektnamen eintragen")
    if name.split(".")[0].strip().upper() in K.WIN_RESERVED:
        raise c.Conflict("„%s“ ist unter Windows als Name gesperrt. Bitte einen anderen Namen wählen." % name)
    base = vault / c.PATHS["projects"]
    if c.WORKPLACE:
        if not kunde:
            raise c.Conflict("Bitte einen Kunden wählen")
        if kern_on(vault):
            with K.Kern(vault) as k:
                t = k.name_taken_text(name)
                if t:
                    raise c.Conflict(t + " Projektnamen müssen eindeutig sein.")
                hit = k.find(kunde_raw, "organisation")[1] or k.find(kunde, "organisation")[1]
            if not hit:
                raise c.Conflict("Die Organisation „%s“ gibt es noch nicht. Bitte zuerst unter Kontakte › Organisationen anlegen "
                                 "(oder den Namen prüfen)." % kunde)
            kunde = hit["name"]
            with _new_lock:     # gleichzeitige Anfragen: nie zwei Ordner für denselben Namen
                with K.Kern(vault) as k:
                    if k._name_taken(name):
                        raise c.Conflict(k.name_taken_text(name) + " Projektnamen müssen eindeutig sein.")
                kd = base / kunde_dir(vault, kunde)
                existed = {p.name for p in kd.iterdir()} if kd.is_dir() else set()
                rel = _wp_project_files(vault, kunde, name, ziel)
                try:
                    kern_write(vault, cfg, lambda k: k.save("projekt", {"name": name, "kunde": kunde, "phase": "Idee", "notiz_pfad": rel, "erkennung": [name]}))
                except Exception:
                    # Datenbank lehnt ab: den eben erzeugten, noch leeren Ordner wieder entfernen, damit kein verwaistes Projekt bleibt
                    fp = (vault / rel).parent
                    if fp.is_dir() and fp.name not in existed and c.inside(base, fp):
                        shutil.rmtree(fp, ignore_errors=True)
                    raise
            return {"ok": True, "path": rel, "name": name}
        if (base / kunde / name).exists():
            raise c.Conflict("Dieses Projekt gibt es schon")
        if not (vault / "Organisationen" / (kunde + ".md")).exists():   # Projekt für neue Organisation: Datei dazu anlegen
            wp_kunde_new(vault, cfg, kunde)
        rel = _wp_project_files(vault, kunde, name, ziel)
        return {"ok": True, "path": rel, "name": name}
    pd = (base / kunde / name) if kunde else (base / name)
    if not c.inside(base, pd):
        raise c.Conflict("Pfad nicht erlaubt")
    if pd.exists():
        raise c.Conflict("Dieses Projekt gibt es schon")
    for sub in ("", "Artefakte", "Gespräche", "Dokumente"):
        (pd / sub).mkdir(parents=True, exist_ok=True)
    tag = re.sub(r"[^a-z0-9äöüß]+", "-", name.lower()).strip("-")[:40] or "projekt"
    today = dt.date.today().isoformat()
    body = ["---", "tags: [projekt, %s]" % tag, "status: aktiv", "date: " + today, "kontakte: []", "---", "",
            "# " + name, "", "## Pinnwand", ""] + (["- Ziel: " + ziel.strip()] if ziel.strip() else []) + \
           ["", "## Was ist das?", "", "", "## Aufgaben", "", "", "## Logbuch", "", "- %s Projekt im Cockpit angelegt" % today, ""]
    main = pd / ("! %s.md" % name)
    c.write_text(main, "\n".join(body), False)
    return {"ok": True, "path": main.relative_to(vault).as_posix(), "name": name}


def project_delete(vault, cfg, name):
    """Projekt entfernen. Mit Datenbank: Datensatz löschen (zurücknehmbar), der Projektordner wandert dabei in den Papierkorb.
    Ohne Datenbank: nur den Ordner in den Papierkorb legen."""
    p = project(name)
    if kern_on(vault):
        def act(k):
            r = next((x for x in k.rows("projekt") if x["notiz_pfad"] == p["path"] or x["name"] == p["name"]), None)
            if not r:
                raise c.Conflict("Projekt nicht in der Datenbank. Bitte unter Einstellungen › Datenbank abgleichen.")
            k.delete("projekt", r["id"], "Projekt gelöscht: " + r["name"])
            return {"ok": True, "kern": True, "typ": "projekt", "id": r["id"]}
        return kern_write(vault, cfg, act, "Projekt gelöscht: " + p["name"])
    return trash_move(vault, cfg, p["dir"] if p.get("is_dir") else p["path"], "Projekt gelöscht: " + p["name"])


def project_status(vault, cfg, rel, status):
    if status == "zurück" and not kern_on(vault):
        status = "Beauftragt"
    if kern_on(vault) and (ps.read(status) != (None, None) or status == "zurück"):
        def act(k):
            r = next((x for x in k.rows("projekt") if x["notiz_pfad"] == rel), None)
            if not r:
                raise c.Conflict("Projekt nicht in der Datenbank. Bitte unter Einstellungen › Datenbank abgleichen.")
            ph = k.phase_vor_archiv(r["id"]) if status == "zurück" and r["phase"] == ps.DONE and not r["paused"] else r["phase"] if status == "zurück" else status
            k.save("projekt", {"phase": ph}, r["id"], "Status: " + (ps.read(ph)[0] or ps.PAUSED))
            ps.settle(k, r["id"])
            return {"ok": True, "phase": ps.label(k.get("projekt", r["id"])), "id": r["id"]}
        return kern_write(vault, cfg, act)
    if ps.read(status) == (None, None):
        raise c.Conflict("Unbekannter Status")
    k = "phase" if c.WORKPLACE else "status"
    return quellen._edit(vault, cfg, rel, "Projektstatus: " + status, lambda L: fm_set(L, k, "%s: %s" % (k, status)))


def label_of(vault, rel):
    """„intern“, „privat“ or "", from the head of the project note."""
    try:
        word = str((c.frontmatter(c.read(c.safe_path(vault, rel)) or "")[0] or {}).get("kennzeichen") or "").strip().lower() if rel else ""
    except (OSError, c.Conflict):
        return ""
    return word if word in ("intern", "privat") else ""


def project_label(vault, cfg, rel, label):
    """Kennzeichen eines Projekts neben der Phase: intern, privat oder leer (Kundenprojekt). Steht im Projektkopf."""
    label = (label or "").strip().lower()
    if label not in ("", "intern", "privat"):
        raise c.Conflict("Unbekanntes Kennzeichen")
    if not label:
        return quellen._edit(vault, cfg, rel, "Kennzeichen entfernt", lambda L: _drop_fm_key(L, "kennzeichen"))
    return quellen._edit(vault, cfg, rel, "Kennzeichen: " + label, lambda L: fm_set(L, "kennzeichen", "kennzeichen: " + label))


def project_role(vault, cfg, rel, rolle):
    """Meine Rolle in einem Projekt (Projektleitung, Mitarbeit, Expertise auf Abruf oder leer). Steht im Projektkopf."""
    rolle = (rolle or "").strip().lower()
    if rolle and rolle not in c.ROLLEN:
        raise c.Conflict("Unbekannte Rolle")
    if not rolle:
        return quellen._edit(vault, cfg, rel, "Meine Rolle entfernt", lambda L: _drop_fm_key(L, "meine_rolle"))
    name = c.ROLLEN[rolle]
    return quellen._edit(vault, cfg, rel, "Meine Rolle: " + name, lambda L: fm_set(L, "meine_rolle", "meine_rolle: " + name))


def projekt_datei(p):
    """Dateiname der Projektnotiz ohne Endung, das Ziel für Verweise. Nach dem Umbenennen heißt die Datei noch wie vorher."""
    return Path(p["path"]).stem


def daily_eintrag(lines, name, text, datei=""):
    """Eintrag in der Daily Note unter dem Abschnitt des Projekts. Gibt es den Abschnitt an dem Tag schon, kommt der Text dazu."""
    datei = datei or "! " + name
    head = "## [[%s|%s]]" % (datei, name) if c.WORKPLACE else "## [[%s]]" % name
    rx = re.compile(r"^##\s+\[\[(?:[^\]|]*/)?(?:! )?(?:%s|%s)(?:\|[^\]]*)?\]\]\s*$" % (re.escape(name), re.escape(re.sub(r"^! ", "", datei))), re.I)
    new = [x.rstrip() for x in text.strip().split("\n")]
    i = next((n for n, x in enumerate(lines) if rx.match(x)), None)
    if i is None:
        while lines and not lines[-1].strip():
            lines = lines[:-1]
        return lines + ["", head, ""] + new + [""]
    j = next((n for n in range(i + 1, len(lines)) if re.match(r"^#{1,2}\s", lines[n])), len(lines))
    k = j
    while k > i + 1 and not lines[k - 1].strip():
        k -= 1
    return lines[:k] + [""] + new + [""] + lines[j:]


def note_new(vault, cfg, pname, title, kind="gespraech", text="", persons=()):
    p = project_(pname)
    if not p.get("is_dir"):
        raise c.Conflict("Dieses Projekt hat keinen eigenen Ordner")
    title = clean_name(title, 90) or ("Gespräch" if kind == "gespraech" else "Notiz")
    today = dt.date.today().isoformat()
    sub = "Gespräche" if kind == "gespraech" else "Artefakte"
    f = vault / p["dir"] / sub / ("%s – %s.md" % (today, title))
    n = 2
    while f.exists():
        f = vault / p["dir"] / sub / ("%s – %s (%d).md" % (today, title, n))
        n += 1
    f.parent.mkdir(parents=True, exist_ok=True)
    link = "[[%s|%s]]" % (p["path"][:-3], p["name"])
    if c.WORKPLACE:
        pl = "[" + ", ".join('"[[%s]]"' % clean_name(x) for x in persons or []) + "]"
        body = ["---", "typ: " + ("gespraech" if kind == "gespraech" else "notiz"), "datum: " + today, 'projekt: "[[%s|%s]]"' % (projekt_datei(p), p["name"]),
                "personen: " + pl, "---", "", "# " + title, "", text.strip(), ""]
        if kind == "gespraech":
            body += ["## Vereinbarungen", "", "", "## Nächste Schritte", "", "- [ ] ", ""]
        c.write_text(f, "\n".join(body), False)
        return {"ok": True, "path": f.relative_to(vault).as_posix()}
    if kind == "gespraech":
        body = ["---", "date: " + today, "tags: [gespräch]", "kontakte: [%s]" % ", ".join(persons or []), "---", "",
                "# %s – %s" % (today, title), "", "Projekt: " + link, "", "## Kernpunkte", "", text.strip(), "",
                "## Vereinbarungen", "", "", "## Nächste Schritte", "", "- [ ] ", ""]
    else:
        body = ["---", "date: " + today, "tags: [notiz]", "---", "", "# " + title, "", "Projekt: " + link, "", text.strip(), ""]
    c.write_text(f, "\n".join(body), False)
    return {"ok": True, "path": f.relative_to(vault).as_posix()}


def project_(name):
    return project(name)


# ======================================================================= Workplace-Ordner ab 2.0 (eine Datei je Person)
def wp_people(p):
    """Ansprechpartner eines Projekts aus dem Verzeichnis: Personen des Kunden, Beteiligte anderer Organisationen,
    in Notizen des Projekts verknüpfte Personen als Vorschlag."""
    ix = c.LAST["ix"]
    pi = ix.find(p["name"], "projekt")
    out, seen = [], set()
    if not pi:
        return {"people": [], "codes": []}

    def row(rel, src):
        q = ix.person_row(rel, pi.get("kunde"))
        seen.add(rel)
        return {"name": q["name"], "funktion": q["funktion"], "inst": q["org"], "src": src, "status": q["status"], "project": p["name"],
                "known": True, "roles": [], "rel": rel, "letzter": q.get("letzter"), "email": str((ix.items[rel].get("fm") or {}).get("email") or "").strip()}
    for rel in pi["beteiligte"]:
        out.append(row(rel, "beteiligt"))
    if pi.get("kunde"):
        for rel in ix.items[pi["kunde"]]["personen"]:
            if rel not in seen:
                out.append(row(rel, "kunde"))
    for rel in pi["erwaehnt"]:
        if rel not in seen:
            out.append(row(rel, "vorschlag"))
    org = ix.items.get(pi.get("kunde") or "", {})
    return {"people": out, "codes": [], "kunde_art": str((org.get("fm") or {}).get("art") or "")}


def _person_file(vault, name):
    return vault / "Personen" / (clean_name(name) + ".md")


def wp_person_add(vault, cfg, kunde, name, funktion="", project=""):
    if kern_on(vault):
        def act(k):
            nm = clean_name(name)
            _, hit = k.find(nm, "person")
            if not hit:
                d = {"name": nm, "funktion": funktion}
                if kunde:
                    d["organisation"] = kunde
                rid = k.save("person", d)
            else:       # vorhandene Person: Eine weitere Organisation kommt dazu, die bisherige bleibt
                rid = hit["id"]
                if kunde:
                    k.zuordnen(rid, kunde, funktion if funktion.strip() else None)
                elif funktion.strip():
                    k.save("person", {"funktion": funktion}, rid)
            if project:
                k.link(project, rid)
            return {"ok": True, "id": rid, "created": not hit}
        return kern_write(vault, cfg, act)
    name = clean_name(name)
    if len(name.split()) < 2:
        raise c.Conflict("Bitte Vor- und Nachnamen eintragen")
    ix = c.LAST.get("ix")
    hit = ix.find(name, "person") if ix else None
    f = (vault / hit["rel"]) if hit else _person_file(vault, name)
    org = ix.find(kunde, "organisation") if (ix and kunde) else None
    if not f.exists():
        lines = ["---", "typ: person", 'organisation: "[[%s]]"' % org["name"] if org else 'organisation: ""',
                 "funktion: " + clean_name(funktion, 120), "aliases: []", "status: aktiv", "---", "", "# " + name, ""]
        c.write_text(f, "\n".join(lines), False)
        res = {"ok": True, "path": f.relative_to(vault).as_posix(), "created": True}
    else:
        rel = f.relative_to(vault).as_posix()

        cur_org = daten.link_target((hit or {}).get("fm", {}).get("organisation") or "") if hit else ""
        if org and cur_org and cur_org.lower() != org["name"].lower():
            raise c.Conflict("%s gehört schon zu %s. Hat die Person gewechselt, bitte unter Kontakte die Organisation ändern." % (name, cur_org))

        def fn(L):
            if org:
                L = fm_set(L, "organisation", 'organisation: "[[%s]]"' % org["name"])
            if funktion.strip():
                L = fm_set(L, "funktion", "funktion: " + clean_name(funktion, 120))
            return L
        res = quellen._edit(vault, cfg, rel, "Person zugeordnet: " + name, fn) if (org or funktion.strip()) else {"ok": True}
    if project:
        _wp_beteiligte(vault, cfg, project, name, add=True)
    return res


def _wp_beteiligte(vault, cfg, project_name, person, add=True):
    if kern_on(vault):
        return kern_write(vault, cfg, lambda k: {"ok": True, "id": k.link(project_name, person, add)})
    pr = project(project_name)
    text = c.read(vault / pr["path"]) or ""
    fm, _ = c.frontmatter(text)
    cur = [daten.link_target(x) for x in c.as_list(fm.get("beteiligte"))]
    new = (cur + [person]) if add and person not in cur else [x for x in cur if x != person] if not add else cur
    if new == cur:
        return {"ok": True, "changed": False}
    val = "beteiligte: [" + ", ".join('"[[%s]]"' % x for x in new) + "]"
    return quellen._edit(vault, cfg, pr["path"], ("Beteiligt: " if add else "Nicht mehr beteiligt: ") + person, lambda L: fm_set(L, "beteiligte", val))


def wp_person_edit(vault, cfg, name, funktion, kunde=""):
    """Funktion ändern. Mit kunde gilt sie für diese Organisation, sonst für die Hauptorganisation."""
    if kern_on(vault):
        def act(k):
            _, hit = k.find(name, "person")
            if not hit:
                raise c.Conflict("Person nicht gefunden")
            org = k.find(kunde, "organisation")[1] if kunde else None
            if org and org["id"] in [x[0] for x in k.weitere(hit["id"])]:
                return {"ok": True, "id": k.zuordnen(hit["id"], org["id"], funktion)}
            return {"ok": True, "id": k.save("person", {"funktion": funktion}, hit["id"])}
        return kern_write(vault, cfg, act)
    ix = c.LAST.get("ix")
    hit = ix.find(name, "person") if ix else None
    if not hit:
        raise c.Conflict("Person nicht gefunden")
    return quellen._edit(vault, cfg, hit["rel"], "Funktion geändert: " + name, lambda L: fm_set(L, "funktion", "funktion: " + clean_name(funktion, 120)))


def _fm_str(v, n=120):
    v = re.sub(r"[\r\n\[\]]", " ", str(v or "")).strip()[:n]
    return json.dumps(v, ensure_ascii=False)


def _karte_speichern(k, typ, hit, d, f):
    """Vorhandene Person oder Organisation ändern. Text, der inzwischen in Obsidian dazukam, wird nie überschrieben:
    Er kommt zuerst in die Datenbank; weicht er vom Stand der geöffneten Karte ab, sagt die App Bescheid."""
    if "notiz" in d:
        k.adopt()
        jetzt = K.clean_text(k.get(typ, hit["id"])["notiz"])
        if K.clean_text(d["notiz"]) == K.clean_text(f.get("notiz_alt")):
            d.pop("notiz")
        elif "notiz_alt" in f and jetzt != K.clean_text(f["notiz_alt"]):
            raise c.Conflict("Die Notiz wurde inzwischen an anderer Stelle geändert. Bitte die Karte schließen und neu öffnen, dann steht der neue Text darin.")
    vorher = f.get("vorher") if isinstance(f.get("vorher"), dict) else {}
    glatt = lambda x: "; ".join(sorted(str(y).strip() for y in x)) if isinstance(x, list) else str(x if x is not None else "").replace("\r", "").strip()
    sicht = k.view(typ, k.get(typ, hit["id"])) if vorher else {}
    for kk in [x for x in d if x in vorher]:        # vorher: Stand der geöffneten Karte
        if glatt(d[kk]) == glatt(vorher[kk]):
            d.pop(kk)
        elif kk != "alias" and glatt(sicht.get(kk)) not in (glatt(vorher[kk]), glatt(d[kk])):
            raise c.Conflict("„%s“ wurde inzwischen an anderer Stelle geändert (jetzt: %s). Bitte schließen und neu öffnen." % (K.LABELS.get(kk, kk), glatt(sicht.get(kk))[:80] or "leer"))
    if str(f.get("neuer_name") or "").strip():
        d["name"] = re.sub(r"\s+", " ", str(f["neuer_name"])).strip()
        if d["name"] == hit["name"] or (vorher and d["name"] == str(f.get("bisher") or "").strip()):      # anderes Fenster hat umbenannt: nicht zurückdrehen
            d.pop("name")
        elif isinstance(d.get("alias"), list):      # der bisherige Name bleibt als weiterer Name, sonst brechen alte Verweise
            d["alias"] = list(d["alias"]) + [hit["name"]]
    elif "neuer_name" in f:
        raise c.Conflict("Bitte einen Namen eintragen")
    rid = k.save(typ, d, hit["id"])
    neu_ = k.get(typ, rid)["name"]
    return {"ok": True, "id": rid, "name": neu_, "kunde": neu_, "alt": hit["name"] if neu_ != hit["name"] else ""}


def wp_person_save(vault, cfg, name, f, create=False):
    """Kontaktkarte speichern. Mit Datenbank sind alle Felder änderbar, auch Name (f["neuer_name"]) und Notiz.
    Ohne Datenbank nur Funktion, Organisation, E-Mail, Telefon; vorher landet eine Kopie im Papierkorb (quellen._edit)."""
    if kern_on(vault):
        def act(k):
            d = {kk: f[kk] for kk in ("funktion", "organisation", "weitere", "alias", "email", "telefon", "status", "notiz") if kk in f}
            if create:
                d["name"] = re.sub(r"\s+", " ", str(name or "")).strip()
                rid = k.save("person", d)
                return {"ok": True, "id": rid, "name": (k.get("person", rid) or {}).get("name") or d["name"]}   # gespeicherter Name
            _, hit = k.find(name, "person")
            if not hit:
                raise c.Conflict("Person nicht gefunden")
            return _karte_speichern(k, "person", hit, d, dict(f, bisher=name))
        return kern_write(vault, cfg, act)
    if str(f.get("neuer_name") or name).strip() != str(name).strip():
        raise c.Conflict("Namen lassen sich erst ändern, wenn der Ordner eine Datenbank hat (Einstellungen › Datenbank)")
    ix = c.LAST.get("ix")
    org_name = str(f.get("organisation") or "").strip()
    org = ix.find(org_name, "organisation") if (ix and org_name) else None
    if org_name and not org:
        raise c.Conflict("Organisation nicht gefunden: " + org_name)
    if create:
        if ix and ix.find(clean_name(name), "person"):
            raise c.Conflict("Diese Person gibt es schon")
        res = wp_person_add(vault, cfg, org["name"] if org else "", name, str(f.get("funktion") or ""))
        rel = res["path"]
    else:
        hit = ix.find(name, "person") if ix else None
        if not hit:
            raise c.Conflict("Person nicht gefunden")
        rel = hit["rel"]

    def fn(L):
        if "funktion" in f:
            L = fm_set(L, "funktion", "funktion: " + clean_name(f.get("funktion"), 120))
        if "organisation" in f:
            L = fm_set(L, "organisation", 'organisation: "[[%s]]"' % org["name"] if org else 'organisation: ""')
        for k in ("email", "telefon"):
            if k in f:
                L = fm_set(L, k, "%s: %s" % (k, _fm_str(f.get(k))))
        return L
    r = quellen._edit(vault, cfg, rel, ("Person angelegt: " if create else "Kontakt geändert: ") + clean_name(name), fn)
    return {"ok": True, "path": rel, "changed": r.get("changed", True)}


def wp_person_remove(vault, cfg, kunde, name, project=""):
    """Entfernen heißt: nicht mehr Beteiligte im Projekt bzw. nicht mehr der Organisation zugeordnet. Die Personendatei bleibt."""
    if kern_on(vault):
        def act(k):
            _, hit = k.find(name, "person")
            if not hit:
                raise c.Conflict("Person nicht gefunden")
            last = lambda: k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0] or 0
            before, org = last(), None if project else k.find(kunde, "organisation")[1]
            if project:
                k.link(project, hit["id"], add=False)
            elif org and org["id"] in [hit["organisation_id"]] + [x[0] for x in k.weitere(hit["id"])]:
                k.zuordnen(hit["id"], org["id"], add=False)
            else:
                for pr in k.rows("projekt"):     # nur beteiligt: aus allen Projekten dieses Kunden nehmen
                    if org and pr["kunde_id"] == org["id"] and hit["id"] in k.beteiligte(pr["id"]):
                        k.link(pr["id"], hit["id"], add=False)
            return {"ok": True, "log": list(range(before + 1, last() + 1))}      # für „Rückgängig“
        return kern_write(vault, cfg, act)
    ix = c.LAST.get("ix")
    hit = ix.find(name, "person") if ix else None
    if project:
        return _wp_beteiligte(vault, cfg, project, hit["name"] if hit else name, add=False)
    if not hit:
        raise c.Conflict("Person nicht gefunden")
    org = ix.find(kunde, "organisation")
    if org and hit.get("org") == org["rel"]:
        return quellen._edit(vault, cfg, hit["rel"], "Organisation entfernt: " + name, lambda L: fm_set(L, "organisation", 'organisation: ""'))
    # Nur erwähnt oder beteiligt: aus allen Projekten dieses Kunden nehmen
    res = {"ok": True, "changed": False}
    for prj in (org or {}).get("projekte", []):
        if hit["rel"] in ix.items[prj]["beteiligte"]:
            res = _wp_beteiligte(vault, cfg, ix.items[prj]["name"], hit["name"], add=False)
    return res


ORG_ARTEN = ("kunde", "interessent", "partner", "netzwerk", "kontakt", "intern")


def wp_kunde_new(vault, cfg, name, f=None):
    """Neue Organisation: nur die Datei in Organisationen/. Kein Projektordner, Projekte kommen getrennt dazu."""
    f = dict(f or {})
    f.setdefault("art", "kunde")
    return wp_org_save(vault, cfg, name, f, create=True)


def wp_org_save(vault, cfg, name, f, create=False):
    if kern_on(vault):
        def act(k):
            d = {kk: v for kk, v in f.items() if kk in ("art", "kurz", "region", "ort", "adresse", "website", "telefon", "email", "notiz", "alias", "kundenstatus", "wiedervorlage", "tags")}
            if create:
                d["name"] = re.sub(r"\s+", " ", str(name or "")).strip()   # Prüfung macht die Datenbank (Punkt am Ende bleibt)
                rid = k.save("organisation", d)
                return {"ok": True, "id": rid, "kunde": (k.get("organisation", rid) or {}).get("name") or d["name"], "created": True}   # gespeicherter Name
            _, hit = k.find(name, "organisation")
            if not hit:
                raise c.Conflict("Organisation nicht gefunden")
            return _karte_speichern(k, "organisation", hit, d, dict(f, bisher=name))
        return kern_write(vault, cfg, act)
    if str(f.get("neuer_name") or name).strip() != str(name).strip():
        raise c.Conflict("Namen lassen sich erst ändern, wenn der Ordner eine Datenbank hat (Einstellungen › Datenbank)")
    name = clean_name(name)
    ix = c.LAST.get("ix")
    art = str(f.get("art") or "").strip().lower()
    if "art" in f and art and art not in ORG_ARTEN:
        raise c.Conflict("Unbekannte Art: " + art)
    if create:
        if len(name) < 2:
            raise c.Conflict("Bitte einen Namen eintragen")
        p = vault / "Organisationen" / (name + ".md")
        if p.exists() or (ix and ix.find(name, "organisation")):
            raise c.Conflict("Diese Organisation gibt es schon")
        lines = ["---", "typ: organisation", "art: " + (art or "kontakt"), "kurz: " + _fm_str(f.get("kurz"), 40), "aliases: []"]
        lines += ["%s: %s" % (k, _fm_str(f.get(k), 200)) for k in ("region", "ort", "adresse", "website", "telefon", "email")]
        lines += ["---", "", "# " + name, ""]
        note = str(f.get("notiz") or "").strip()
        if note:
            lines += [note[:2000], ""]
        c.write_text(p, "\n".join(lines), False)
        return {"ok": True, "kunde": name, "path": p.relative_to(vault).as_posix(), "created": True}
    hit = ix.find(name, "organisation") if ix else None
    if not hit:
        raise c.Conflict("Organisation nicht gefunden")

    def fn(L):
        for k in ("art", "kurz", "region", "ort", "adresse", "website", "telefon", "email"):
            if k in f:
                L = fm_set(L, k, "art: " + art if k == "art" else "%s: %s" % (k, _fm_str(f.get(k), 200)))
        return L
    r = quellen._edit(vault, cfg, hit["rel"], "Organisation geändert: " + name, fn)
    return {"ok": True, "path": hit["rel"], "changed": r.get("changed", True)}


# ======================================================================= Kern (Datenbank, ab 2.0)
def kern_on(vault):
    """Datenbank-Betrieb: nur im Workplace-Modus und nur, wenn der Ordner eine Datenbank hat."""
    return bool(c.WORKPLACE) and K.exists(vault)


def kern_of(vault):
    """Offene Kern-Datenbank, wenn der Workplace-Ordner eine hat. Aufrufer schließt sie (with)."""
    return K.Kern(vault) if kern_on(vault) else None


PATH_MAX = 259      # Windows nimmt im ganzen Pfad höchstens so viele Zeichen an, für einen Ordner elf weniger
TXT = ".txt"


def _bin_target(folder, name, sub="", is_dir=False):
    """Freier Platz im Papierkorb-Ordner für eine Datei oder einen Ordner. Wird der Pfad unter Windows zu lang, werden erst der
    Unterordner und dann der Name gekürzt. Die alte Stelle steht vollständig in undo.json."""
    room = PATH_MAX - len(str(folder)) - 1 - (11 if is_dir else len(TXT))
    p = Path(name)
    stem, ext = (name, "") if is_dir else (p.stem, p.suffix)
    if sub:
        left = room - len(name) - 1
        sub = sub[-left:].strip(" .–") if left >= 12 else ""
    parent = folder / sub if sub else folder
    room -= len(sub) + 1 if sub else 0
    n = 1
    while True:
        tail = (" (%d)" % n if n > 1 else "") + ext
        dst = parent / (stem[:max(8, room - len(tail))].rstrip(" .") + tail)
        if not dst.exists() and not dst.with_name(dst.name + TXT).exists():
            return dst
        n += 1


def _into_bin(folder, src, sub=""):
    """Verschiebt eine Datei oder einen Ordner in den Papierkorb-Ordner. Gibt den neuen Ort und die Notizen mit angehängtem .txt zurück."""
    is_dir = src.is_dir()
    dst = _bin_target(folder, src.name, sub, is_dir)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(src), str(dst))
    except OSError:
        if not is_dir and src.is_file() and dst.is_file():
            dst.unlink()        # Original gesperrt: die eben angelegte Kopie nicht liegen lassen, sonst kommt bei jedem Versuch eine dazu
        raise
    renamed = []
    targets = [dst] if not is_dir else [Path(dp) / fn for dp, _, fns in os.walk(dst) for fn in fns]
    for f in targets:
        if f.suffix.lower() == ".md" and not f.with_name(f.name + TXT).exists():      # gibt es „x.md.txt“ schon, bleibt der Name
            try:
                f.rename(f.with_name(f.name + TXT))
            except OSError:     # Pfad zu lang oder Datei gesperrt: Die Notiz behält ihren Namen, der Ordner bleibt zurücknehmbar
                continue
            renamed.append(f.relative_to(folder).as_posix())
    return dst.relative_to(folder).as_posix(), renamed


def _drop_empty(folder):
    """Einen leeren Papierkorb-Ordner wieder wegnehmen. rmdir entfernt nur, was wirklich leer ist."""
    for d in sorted((x for x in folder.rglob("*") if x.is_dir()), key=lambda x: len(x.parts), reverse=True) + [folder]:
        try:
            d.rmdir()
        except OSError:
            pass


class _Bin:
    """Sammelt alle Dateien eines Abgleichs in EINEM Papierkorb-Ordner (mit Zurücknehmen)."""
    def __init__(self, vault, cfg, label):
        self.vault, self.cfg, self.label, self.folder, self.moved = vault, cfg, label, None, []

    def __call__(self, rel, why):
        p = self.vault / rel
        if not p.exists():
            return
        if self.folder is None:
            self.folder = neu._trash_dir(self.vault, self.cfg, self.label)
        to, renamed = _into_bin(self.folder, p, Path(rel).parent.as_posix().replace("/", " – ")[-80:])
        self.moved.append({"from": rel, "to": to, "renamed": renamed, "why": why})

    def finish(self):
        if self.folder is None:
            return
        if not self.moved:      # nichts verschoben: kein Eintrag im Papierkorb
            return _drop_empty(self.folder)
        neu._write_record(self.folder, {"action": "trash", "label": self.label, "when": dt.datetime.now().isoformat(timespec="seconds"),
                                        "changes": [], "skipped": [], "copies": [], "undone": None, "error": None, "moved": self.moved})


SYNC_GONE = "Projektnotiz nicht mehr im Ordner: "


def _drop_fm_key(L, key_):
    if not L or L[0].lstrip("\ufeff").strip() != "---":
        return L
    end = next((i for i in range(1, len(L)) if L[i].strip() == "---"), None)
    if end is None:
        return L
    out, skip = [], False
    for i, x in enumerate(L):
        if 0 < i < end:
            if re.match(r"^%s\s*:" % re.escape(key_), x):
                skip = True
                continue
            if skip and re.match(r"^\s+(-|\S)", x) and not re.match(r"^[\wÄÖÜäöüß-]+\s*:", x):
                continue
            skip = False
        out.append(x)
    return out


def _last_log(k, rid):
    r = k.db.execute("SELECT aktion, text FROM protokoll WHERE ref_id = ? ORDER BY nr DESC LIMIT 1", (rid,)).fetchone()
    return dict(r) if r else {"aktion": "", "text": ""}


def _project_note_folder(vault, rel):
    """Ordner, der zu einer Projektnotiz gehört (der eigene Projektordner), sonst nur die Notiz selbst."""
    p = vault / rel
    root = vault / c.PATHS["projects"]
    d = p.parent
    stem = p.stem[2:] if p.stem.startswith("! ") else p.stem
    # nur der eigene Projektordner (heißt wie die Notiz), nie ein Kundenordner mit weiteren Projekten
    if d.name == stem and c.inside(root, d) and d.resolve() != root.resolve() and d.parent.resolve() != d.resolve():
        return d.relative_to(vault).as_posix()
    return rel


def _restore_from_trash(vault, cfg, rel):
    """Projektordner (oder -notiz) aus dem jüngsten passenden Papierkorb-Eintrag zurücklegen. Gibt True, wenn es geklappt hat.
    Läuft im Abgleich unter c._write_lock, deshalb ohne neu.trash_undo (das nähme die Sperre ein zweites Mal)."""
    want = {rel, _project_note_folder(vault, rel)}
    base = vault / neu.trash_rel(cfg)
    if not base.is_dir():
        return False
    for d in sorted((x for x in base.iterdir() if (x / "undo.json").is_file()), key=lambda x: x.name, reverse=True):
        try:
            rec = json.loads((d / "undo.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if rec.get("undone") or not any(m.get("from") in want for m in rec.get("moved") or []):
            continue
        back, skipped = undo_moved(vault, d, rec)
        if not back:
            return False
        rec["undone"] = dt.datetime.now().isoformat(timespec="seconds")
        rec["undo_skipped"] = skipped
        neu._write_record(d, rec)
        return True
    return False


def _sync_projects(vault, cfg, k, b, notes):
    """Projektordner und Datenbank abgleichen. Regeln:
    - Notiz im Ordner, Datensatz vom Abgleich gelöscht → wieder aktiv. Vom Menschen gelöscht → Ordner in den Papierkorb.
    - Datensatz aktiv, Notiz fehlt: ohne Notizpfad (neu über Datenbank, CSV, Kommandozeile) oder gerade zurückgeholt →
      Ordner anlegen; sonst bleibt das Projekt und work/place meldet den fehlenden Ordner.
    - Ordner oder Notiz umbenannt oder verschoben: work/place merkt sich den Ort. Der Name des Projekts ändert sich nicht.
    - Ist der Projektordner nicht erreichbar oder fehlen auf einmal viele Projekte, kommt dafür ein einziger Hinweis."""
    root = vault / c.PATHS["projects"]
    found = {}
    if root.is_dir():
        for dp, dns, fns in os.walk(root):
            top = Path(dp) == root
            dns[:] = [d for d in dns if not d.startswith(".") and d not in ("Gespräche", "Artefakte", "Dokumente") and (top or d != "_Archiv")]
            for fn in fns:
                if fn.endswith(".md"):
                    f = Path(dp) / fn
                    fm, _ = c.frontmatter(K.read_text(f) or "")
                    if str(fm.get("typ") or "") == "projekt":
                        found.setdefault(str(fm.get("id") or ""), []).append(f.relative_to(vault).as_posix())
    rows = k.rows("projekt", deleted=True)
    active = [r for r in rows if not r["geloescht"] and r["notiz_pfad"]]
    gone = [r for r in active if not found.get(r["id"]) and not (vault / r["notiz_pfad"]).is_file()]
    if active and (not root.is_dir() or (len(gone) >= 3 and len(gone) * 2 > len(active))):
        notes.append({"art": "kern", "text": "Der Projektordner ist gerade nicht (vollständig) erreichbar: %d von %d Projektnotizen fehlen. "
                      "Nichts verändert; bitte Sync/Netzlaufwerk prüfen." % (len(gone), len(active)), "rel": c.PATHS["projects"]})
        return
    for r in rows:
        paths = found.get(r["id"]) or []
        if paths and r["geloescht"]:
            last = _last_log(k, r["id"])
            if last["text"].startswith(SYNC_GONE):
                try:
                    k.restore("projekt", r["id"])
                except K.KernFehler as ex:
                    notes.append({"art": "kern", "text": "Projekt %s ist wieder im Ordner, aber: %s" % (r["name"], ex), "rel": paths[0]})
                    continue
            else:       # in der Datenbank gelöscht: Projektordner in den Papierkorb, damit überall dasselbe gilt
                # nur die eigene Notiz; eine Kopie mit derselben ID (z. B. Ordner als Vorlage kopiert) bleibt und wird als doppelt gemeldet
                for pth in ([p for p in paths if p == r["notiz_pfad"]] or paths[:1]):
                    try:
                        b(_project_note_folder(vault, pth), "Projekt gelöscht: " + r["name"])
                    except OSError as ex:
                        notes.append({"art": "kern", "text": K.NOT_BINNED % (pth, ex.strerror or ex), "rel": pth})
                continue
        if paths and not r["geloescht"] and r["notiz_pfad"] not in paths:
            if not r["notiz_pfad"]:       # gerade angelegt: kein eigener Eintrag im Protokoll, sonst lässt sich das Anlegen nie zurücknehmen
                k.db.execute("UPDATE projekt SET document_id = ? WHERE id = ?", (k.document(paths[0]), r["id"]))
            else:
                alt, neu_ = (re.sub(r"^! ", "", Path(x).stem) for x in (r["notiz_pfad"], paths[0]))
                here, there = r["notiz_pfad"].rsplit("/", 1)[0], paths[0].rsplit("/", 1)[0]
                if here != there and here.count("/") and not (vault / here).is_dir():
                    k.moved(here, there)        # auch Aufgaben, Nachweise und Bilder aus diesem Ordner liegen jetzt dort
                k.save("projekt", {"notiz_pfad": paths[0]}, r["id"], "Projektnotiz verschoben: " + r["name"])
                if alt != neu_ and K.safe_file(r["name"]).casefold() == alt.casefold():
                    notes.append({"art": "hand", "text": "Die Notiz von Projekt %s wurde in „%s“ umbenannt. In work/place heißt das Projekt weiter %s. Soll der neue Name gelten, ändere ihn auf der Projektseite." % (r["name"], neu_, r["name"]), "rel": paths[0]})
        if not paths and not r["geloescht"]:
            if r["notiz_pfad"] and (vault / r["notiz_pfad"]).is_file():
                continue        # Notiz ohne ID im Kopf: ID schreibt der Abgleich gleich hinein
            last = _last_log(k, r["id"])
            if r["notiz_pfad"] and last["aktion"] in ("wiederhergestellt", "zurückgenommen"):
                # gerade in der Datenbank zurückgeholt: Ordner samt Inhalt aus dem Papierkorb zurücklegen, nie ein leeres Gerüst
                if _restore_from_trash(vault, cfg, r["notiz_pfad"]):
                    continue
                notes.append({"art": "kern", "text": "Projekt %s ist zurückgeholt, sein Ordner liegt aber nicht mehr im Papierkorb. "
                              "Bitte den Ordner zurücklegen oder das Projekt wieder löschen." % r["name"], "rel": r["notiz_pfad"]})
                continue
            if not r["notiz_pfad"]:
                kunde = k.name_of("organisation", r["kunde_id"])
                if not kunde:
                    notes.append({"art": "kern", "text": "Projekt %s hat keinen gültigen Kunden, deshalb noch kein Projektordner" % r["name"], "rel": ""})
                    continue
                try:
                    rel = _wp_project_files(vault, kunde, r["name"], phase=ps.label(r))
                except c.Conflict as ex:
                    notes.append({"art": "kern", "text": "Projekt %s: %s" % (r["name"], ex), "rel": ""})
                    continue
                k.db.execute("UPDATE projekt SET document_id = ? WHERE id = ?", (k.document(rel), r["id"]))      # gehört zum Anlegen, kein eigener Eintrag
            else:
                notes.append({"art": "kern", "text": "Der Ordner von Projekt %s fehlt. Das Projekt bleibt mit allen Angaben in work/place. Leg den Ordner zurück oder lösche das Projekt in work/place." % r["name"], "rel": r["notiz_pfad"]})
    for rid, paths in found.items():
        if rid and len(paths) > 1:
            notes.append({"art": "doppelt", "text": "Mehrere Projektnotizen mit derselben ID: " + ", ".join(paths), "rel": paths[1]})


def _names(v):
    if v is None:
        return []
    L = v if isinstance(v, list) else [v]
    return sorted(re.sub(r"^\[\[|\]\]$", "", str(x).strip()).split("|")[0].strip().casefold() for x in L if str(x).strip())


def _head_vals(phase, kunde, bet):
    # „pausiert“ aus 2.3.0 und „Pausiert“ sind dasselbe: eine andere Schreibweise ist keine Änderung von Hand
    return {"phase": ps.label({"phase": phase}) if ps.read(phase) != (None, None) else str(phase or "").strip(), "kunde": _names(kunde or None), "beteiligte": _names(bet)}


# Projektnotiz und Datenbank: Kopf, Ziel und Stand gelten aus der Datenbank, die Notiz zeigt sie nur. Gelesen werden sie genau
# einmal, wenn work/place eine Notiz zum ersten Mal sieht oder die Datenbank auf 2.6.0 umgezogen ist.
# Added to every job that writes into project notes, also to own versions in the data folder.
HEAD_JOBS = {"diktat", "sprachnotizen", "eingang"}
HEAD_RULE = """

## Status, Beteiligte, Ziel und Stand eines Projekts (gilt immer, auch wenn oben oder in CLAUDE.md etwas anderes steht)
- Diese Angaben stehen in der Datenbank von work/place, die Projektnotiz zeigt sie nur an. Ändere in Projektnotizen weder den Kopf noch die Pinnwand (Ziel, Stand) und trage dort keine Kontakte oder Statusänderungen nach.
- Nennt die Quelle einen neuen Status, ein neues Ziel, einen neuen Stand oder neue Beteiligte, schreib je Angabe eine Zeile ohne Kästchen in die Daily Note unter `## Unklar (bitte prüfen)`: `- In work/place eintragen: [[<Projekt-Hauptnotiz>]], <Angabe>: <neuer Wert>`. <Angabe> ist genau Status, Ziel, Stand oder Beteiligte. work/place zeigt die Zeile als Vorschlag, und der Nutzer entscheidet.
- Aufgaben, Erkenntnisse und Entscheidungen kommen weiter in die Projektnotiz."""
NOTE_WORDS = {"phase": "Status", "kunde": "Kunde", "beteiligte": "Beteiligte", "ziel": "Ziel", "stand": "Stand"}


def _note_values(fm, text):
    pin = read_pin(text)
    return dict(_head_vals(fm.get("phase"), fm.get("kunde"), fm.get("beteiligte")), ziel=project_plan._line(pin["ziel"]), stand=_state_lines(pin["notiz"]))


def _state_lines(text):
    return [l.strip() for l in str(text or "").splitlines() if l.strip()]


def _db_values(k, r):
    v = k.view("projekt", r)
    return dict(_head_vals(v["phase"], v["kunde"], v["beteiligte"]), ziel=project_plan.objective(k, r["id"]), stand=_state_lines(project_plan.state(k, r["id"])))


def _mark(values):
    """Prüfsumme dessen, was in der Notiz steht. Weicht sie später ab, hat jemand die Notiz von Hand geändert."""
    return hashlib.sha1(json.dumps(values, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _meta(k, key):
    r = k.db.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
    return r["v"] if r else None


def _first_look(k, r, note, text):
    """Übernimmt einmal, was nur in der Notiz steht oder dort seit dem letzten Abgleich geändert wurde. Gibt die Felder zurück,
    bei denen die Datenbank gilt, obwohl die Notiz etwas anderes sagt."""
    pid = r["id"]
    look = json.loads(_meta(k, upgrade.LOOK + pid) or "null")
    old, db, left = look or {}, _db_values(k, r), []
    head = old.get("head")
    if head:
        head = dict(head, phase=_head_vals(head.get("phase"), "", [])["phase"])
        for f in ("phase", "kunde", "beteiligte"):
            if note[f] != db[f] and note[f] != head.get(f):
                if f == "phase" and ps.read(note[f]) != (None, None):
                    k.save("projekt", {"phase": note[f]}, pid, "Status aus der Projektnotiz übernommen: " + r["name"])
                    ps.settle(k, pid)
                else:
                    left.append(f)
    goal, seen = note["ziel"], old.get("goal")
    if goal != db["ziel"]:
        if (goal and not db["ziel"] and seen is None) or (seen is not None and goal != seen and db["ziel"] == seen):
            project_plan.take_goal(k, pid, goal)
        elif goal and goal != seen:
            left.append("ziel")
    if note["stand"] != db["stand"]:
        newer = k.db.execute("SELECT 1 FROM current_state WHERE projekt_id = ? AND created > ?", (pid, old.get("at") or "")).fetchone()
        if (note["stand"] or look) and not newer:
            project_plan.set_state(k, pid, read_pin(text)["notiz"], source="note")
        elif note["stand"]:
            left.append("stand")
    return left


def kern_sync(vault, cfg, k=None, label="Abgleich mit der Datenbank", persist=True):
    """Spiegel-Dateien und Projektköpfe aus der Datenbank schreiben, Projektordner abgleichen (siehe _sync_projects).
    Fehler bei einzelnen Dateien werden Hinweise, damit eine schon gespeicherte Änderung nie als Fehler erscheint."""
    own = k is None
    k = k or kern_of(vault)
    if not k:
        return []
    notes = []
    _sync_lock.acquire()        # Zwei Abgleiche gleichzeitig: Der langsamere schriebe einen alten Stand in die Notiz, der danach wie von Hand geändert aussieht
    b = _Bin(vault, cfg, label)
    try:
        with c._write_lock:
            try:
                _sync_projects(vault, cfg, k, b, notes)
            except Exception as ex:     # nie die ganze Aktion scheitern lassen
                notes.append({"art": "kern", "text": "Abgleich der Projektordner unterbrochen: %s" % ex, "rel": ""})
            try:
                notes += k.mirror(trash=b)
            except Exception as ex:
                notes.append({"art": "kern", "text": "Spiegel-Dateien nicht vollständig geschrieben: %s" % ex, "rel": ""})
        for r in k.rows("projekt"):
            rel = r["notiz_pfad"]
            if not rel or not (vault / rel).is_file():
                continue
            r = k.get("projekt", r["id"])       # Stand von jetzt: Bis hierher kann eine andere Änderung gespeichert sein
            if not r or r["geloescht"]:
                continue
            try:
                text = K.read_text(vault / rel) or ""
                fm, _ = c.frontmatter(text)
                note = _note_values(fm, text)
                fresh = time.time() - (vault / rel).stat().st_mtime < 300     # gerade von der App angelegt: keine Kopie nötig
                bound = str(fm.get("id") or "") == r["id"]
                seen = _meta(k, "note_" + r["id"])
                if seen is None:
                    hand = _first_look(k, r, note, text)
                    r = k.get("projekt", r["id"])
                    db = _db_values(k, r)
                else:
                    db = _db_values(k, r)
                    hand = [f for f in NOTE_WORDS if note[f] != db[f]] if seen != _mark(note) else []
                want, pin = k.project_frontmatter(r["id"]), read_pin(text)
                new_pin = (project_plan.objective(k, r["id"]), pin["kern"], project_plan.state(k, r["id"])) if (note["ziel"], note["stand"]) != (db["ziel"], db["stand"]) else None
            except Exception as ex:
                notes.append({"art": "kern", "text": "Projektnotiz %s nicht gelesen: %s" % (rel, ex), "rel": rel})
                continue

            def fn(L, want=want, new_pin=new_pin):
                L = _drop_fm_key(L, "alias")     # alter Schlüssel → aliases (nur im Kopf, mit mehrzeiliger Liste)
                if "projektname" not in want:
                    L = _drop_fm_key(L, "projektname")
                for key_, line in want.items():
                    L = fm_set(L, key_, line)
                return set_pin(L, *new_pin) if new_pin else L
            try:
                if ps.same(fm.get("phase"), ps.label(r)):
                    want["phase"] = "phase: " + str(fm.get("phase")).strip()        # nur anders geschrieben als heute: die Notiz bleibt, wie sie ist
                if hand:
                    notes.append({"art": "hand", "text": "Projekt %s: %s in der Notiz von Hand geändert. Es gilt, was in work/place steht, die Version der Notiz liegt im Papierkorb. "
                                  "Ändern bitte auf der Projektseite." % (r["name"], ", ".join(NOTE_WORDS[f] for f in hand)), "rel": rel})
                quellen._edit(vault, cfg, rel, "Projektnotiz an die Datenbank angebunden: " + r["name"], fn,
                              trash=bool(hand) or (not bound and not fresh))
                text = K.read_text(vault / rel) or ""
                k.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("note_" + r["id"], _mark(_note_values(c.frontmatter(text)[0], text))))
                k.db.execute("DELETE FROM meta WHERE k = ?", (upgrade.LOOK + r["id"],))
            except Exception as ex:
                notes.append({"art": "kern", "text": "Projektkopf %s nicht geschrieben: %s" % (rel, ex), "rel": rel})
        notes = [n for n in notes if n]
        try:
            if persist:
                k.hinweise_add([n for n in notes if n.get("art") in ("hand", "doppelt", "kern")])
        except Exception:
            pass
    finally:
        try:
            b.finish()
        finally:
            _sync_lock.release()
        if own:
            k.close()
    return notes


def institutions_once(vault, k):
    """Until 2.5 the file INST_FILE was read next to the database. Its names are compared once, what the
    database does not know becomes a notice. Afterwards nothing reads the file any more."""
    if _meta(k, "institutions_seen") is not None:
        return
    text = K.read_text(vault / INST_FILE()) or ""
    body = c.frontmatter(text)[1] if text else ""
    names = [("Person", x[0], "person") for x in c.md_table(body, "Personen") if x[0]] + [("Organisation", x[1], "organisation") for x in c.md_table(body, "Institutionen") if len(x) > 1 and x[1]]
    new = ["%s %s" % (word, n) for word, n, t in names if not k.find(n, t)[1]]
    if new:
        k.hinweise_add([{"art": "kern", "text": "%s nur in %s, nicht in den Kontakten: %s%s. Bitte bei Bedarf unter Kontakte anlegen, die Datei wird nicht mehr gelesen." % (
            "1 Eintrag steht" if len(new) == 1 else "%d Einträge stehen" % len(new), INST_FILE(), ", ".join(new[:15]), " und weitere" if len(new) > 15 else ""), "rel": INST_FILE()}])
    k.db.execute("INSERT INTO meta (k, v) VALUES ('institutions_seen', ?)", (str(len(new)),))


def kern_build(vault, cfg, apply=False):
    """Datenbank aus den vorhandenen Dateien aufbauen. Ohne apply nur Probelauf (Bericht, nichts geschrieben).
    Der echte Aufbau läuft in eine Zwischendatei; erst wenn alles geklappt hat, wird sie zur kern.db."""
    if not c.WORKPLACE:
        raise c.Conflict("Die Datenbank gibt es für work/place-Ordner (mit Organisationen/ und Personen/)")
    if not apply:
        k = K.Kern.probe(vault, K.db_path(vault) if K.exists(vault) else None)
        try:
            rep = k.import_files(c.frontmatter, apply=True)
        finally:
            k.close()
        rep["angewendet"] = False
        return rep
    if K.exists(vault):
        raise c.Conflict("Die Datenbank gibt es schon")
    tmp = K.db_path(vault).with_name("kern.db.aufbau")
    if tmp.exists():
        tmp.unlink()        # Rest eines abgebrochenen Aufbaus (eigene Zwischendatei der App)
    k = K.Kern(vault, create=True, path=str(tmp))
    try:
        rep = k.import_files(c.frontmatter, apply=True)
    except Exception:
        k.close()
        tmp.unlink()
        raise
    k.close()
    os.replace(str(tmp), str(K.db_path(vault)))
    with K.Kern(vault) as k:
        rep["spiegel"] = kern_sync(vault, cfg, k, "Übernahme in die Datenbank", persist=False)
    report = ["---", "typ: protokoll", "aktion: Datenbank aufgebaut", "datum: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "---", "",
              "# Datenbank aufgebaut", "", "Übernommen: " + ", ".join("%d %s" % (n, t) for t, n in rep["angelegt"].items()), ""]
    if rep["fehler"]:
        report += ["## Nicht übernommen", ""] + ["- %s: %s" % (x["datei"], x["text"]) for x in rep["fehler"]] + [""]
    if rep["hinweise"]:
        report += ["## Hinweise", ""] + ["- %s: %s" % (x["datei"], x["text"]) for x in rep["hinweise"]] + [""]
    report += ["Die ursprünglichen Dateien liegen im Papierkorb (Ordner „Übernahme in die Datenbank“).", ""]
    c.write_text(vault / "System" / ("Datenbank aufgebaut %s.md" % dt.datetime.now().strftime("%Y-%m-%d %H-%M")), "\n".join(report), False)
    return rep


def _kern_err(fn):
    """KernFehler und gesperrte Datenbank als normale Meldung an die Oberfläche geben (409 statt 500)."""
    import sqlite3

    def w(*a, **kw):
        try:
            return fn(*a, **kw)
        except K.KernFehler as ex:
            raise c.Conflict(str(ex))
        except sqlite3.OperationalError as ex:
            if "locked" in str(ex) or "busy" in str(ex):
                raise c.Conflict("Die Datenbank ist gerade belegt (Sicherung oder Sync). Bitte gleich noch einmal versuchen.")
            raise
        except sqlite3.IntegrityError as ex:
            raise c.Conflict("Nicht gespeichert, die Prüfung der Datenbank hat abgelehnt: %s" % ex)
    w.__name__ = fn.__name__
    return w


@_kern_err
def kern_write(vault, cfg, action, label="Abgleich mit der Datenbank"):
    """Eine Änderung am Kern mit anschließendem Abgleich. action(k) bekommt die offene Datenbank.
    Das Ergebnis bekommt die Hinweise des Abgleichs unter „hinweise“ (wenn es ein dict ist)."""
    with K.Kern(vault) as k:
        res = action(k)
        notes = kern_sync(vault, cfg, k, label)
    if isinstance(res, dict) and notes:
        res = dict(res, abgleich=notes)
    return res


kern_read = _kern_err(lambda vault, fn: _kern_read(vault, fn))


def _kern_read(vault, fn):
    with K.Kern(vault) as k:
        return fn(k)


# ======================================================================= Löschen = in den Papierkorb verschieben
def _trash_allowed(vault: Path, cfg, p: Path):
    roots = [vault / c.PATHS[k] for k in ("projects", "daily", "inbox")] + \
        ([vault / d for d in ("Personen", "Organisationen", "Termine", org_logos.DIR)] if c.WORKPLACE else []) + [vault / "Gespräche"]
    if not any(c.inside(r, p) and p.resolve() != r.resolve() for r in roots):
        raise c.Conflict("Löschen geht nur in Projekten, Daily Notes, der Inbox und (im work/place) bei Personen, Organisationen und Terminen")
    if c.inside(vault / neu.trash_rel(cfg), p):
        raise c.Conflict("Liegt schon im Papierkorb")


def trash_move(vault: Path, cfg, rel, label=""):
    """Verschiebt Datei oder Ordner in den Cockpit-Papierkorb. Notizen bekommen dort die Endung .md.txt,
    damit ihre Aufgaben nicht doppelt zählen. „Zurücknehmen“ legt alles wieder an die alte Stelle."""
    if not isinstance(rel, str) or not rel or ".." in Path(rel).parts or Path(rel).is_absolute() or re.match(r"^[A-Za-z]:", rel):
        raise c.Conflict("Pfad nicht erlaubt")
    p = (vault / rel)
    if not p.exists():
        raise c.Conflict("Nicht gefunden: " + rel)
    _trash_allowed(vault, cfg, p)
    if kern_on(vault) and Path(rel).parts[0] in ("Organisationen", "Personen", "Termine"):
        if p.is_dir():
            raise c.Conflict("Ganze Ordner bei Personen, Organisationen und Terminen bitte nicht löschen, nur einzelne Einträge")
        row = kern_read(vault, lambda k: k.db.execute("SELECT ref_id FROM spiegel WHERE pfad = ?", (Path(rel).as_posix(),)).fetchone())
        if row:
            # Kern-Datensatz: in der Datenbank als gelöscht markieren, der Abgleich legt die Spiegel-Datei in den Papierkorb
            rid = row["ref_id"]
            typ = next(t for t, pre in K.PREFIX.items() if rid.startswith(pre + "-"))
            lab = label or ("Gelöscht: " + p.stem)
            return kern_write(vault, cfg, lambda k: k.delete(typ, rid, lab) or {"ok": True, "kern": True, "typ": typ, "id": rid}, lab)
        # Datei ohne Datensatz (eigene Notiz o. Ä.): ganz normal in den Papierkorb
    with c._write_lock:
        folder = neu._trash_dir(vault, cfg, label or ("Gelöscht: " + p.name))
        try:
            to, renamed = _into_bin(folder, p)
        except OSError:
            _drop_empty(folder)
            raise
    neu._write_record(folder, {"action": "trash", "label": label or ("Gelöscht: " + p.name), "when": dt.datetime.now().isoformat(timespec="seconds"),
                               "changes": [], "skipped": [], "copies": [], "undone": None, "error": None,
                               "moved": [{"from": Path(rel).as_posix(), "to": to, "renamed": renamed}]})
    return {"ok": True, "trash": folder.name}


def kern_after_undo(vault, cfg, rec):
    """Nach „Zurücknehmen“ im Papierkorb: Datensätze der zurückgelegten Dateien (Personen, Organisationen, Termine,
    Projektnotizen) in der Datenbank wieder aktiv setzen, sonst räumt der nächste Abgleich sie gleich wieder weg."""
    if not kern_on(vault):
        return []
    ids = []
    for m in rec.get("moved") or []:
        p = vault / m["from"]
        files = [p] if p.is_file() else ([Path(dp) / fn for dp, _, fns in os.walk(p) for fn in fns] if p.is_dir() else [])
        for f in files:
            if f.suffix.lower() == ".md":
                fm, _ = c.frontmatter(K.read_text(f) or "")
                if fm.get("id") and str(fm.get("typ") or "") in K.TYPES:
                    ids.append((str(fm["typ"]), str(fm["id"])))
    if not ids:
        return []
    out = []

    def act(k):
        for typ, rid in ids:
            r = k.get(typ, rid)
            if r and r["geloescht"]:
                try:
                    k.restore(typ, rid)
                except K.KernFehler as ex:
                    out.append("%s: %s" % (r.get("name") or r.get("titel"), ex))
        return {}
    kern_write(vault, cfg, act)
    return out


def undo_pruefen(vault, folder, rec):
    """Alte Spiegel-Datei nach einer Umbenennung: Die Datenbank schreibt längst die neue, der nächste Abgleich räumt die alte
    sofort wieder weg. Statt Erfolg zu melden, den richtigen Weg nennen."""
    mv = [m for m in rec.get("moved") or [] if Path(m["from"]).parts[:1] and Path(m["from"]).parts[0] in ("Organisationen", "Personen", "Termine")]
    if not mv or len(mv) != len(rec.get("moved") or []) or not kern_on(vault):
        return
    alt = 0
    for m in mv:
        f = folder / (m["to"] + ".txt")
        f = f if f.is_file() else folder / m["to"]
        if not f.is_file():
            return
        rid = str(c.frontmatter(K.read_text(f) or "")[0].get("id") or "")
        row = kern_read(vault, lambda k: k.db.execute("SELECT pfad FROM spiegel WHERE ref_id = ?", (rid,)).fetchone()) if rid else None
        if row and row["pfad"] != m["from"] and (vault / row["pfad"]).is_file():
            alt += 1
    if alt == len(mv):
        raise c.Conflict("Diese Datei hat die Datenbank nach einer Umbenennung ersetzt. Den alten Namen holst du unter "
                         "Einstellungen › Datenbank › Protokoll mit „Rückgängig“ zurück.")


def undo_moved(vault: Path, folder: Path, rec):
    back, skipped = 0, []
    for m in rec.get("moved") or []:
        src, dst = folder / m["to"], vault / m["from"]
        if dst.exists():
            skipped.append("%s (an der alten Stelle liegt inzwischen etwas Neues)" % m["from"])
            continue
        if not src.exists() and (folder / (m["to"] + ".txt")).exists():
            src = folder / (m["to"] + ".txt")
        if not src.exists():
            skipped.append(m["from"])
            continue
        for r in m.get("renamed") or []:
            f = folder / (r + ".txt")
            if f.exists() and not (folder / r).exists():
                f.rename(folder / r)
        src = folder / m["to"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        back += 1
    return back, skipped


# ======================================================================= Lagebild
def _week(d):
    return (d - dt.timedelta(days=d.weekday())).isoformat()


def _changed(vault, rel):
    try:
        return dt.datetime.fromtimestamp((vault / rel).stat().st_mtime).isoformat(timespec="minutes")
    except OSError:
        return ""


def pulse(vault, p, secs, notes, files, today):
    weeks = [(today - dt.timedelta(days=today.weekday() + 7 * i)) for i in range(11, -1, -1)]
    idx = {w.isoformat(): i for i, w in enumerate(weeks)}
    v = [0] * 12
    for s in secs:
        i = idx.get(_week(dt.date.fromisoformat(s["date"])))
        if i is not None:
            v[i] += 2
    for n in notes:
        try:
            i = idx.get(_week(dt.date.fromisoformat(n["date"])))
        except ValueError:
            i = None
        if i is not None:
            v[i] += 2
    for f in files:
        if not f["dir"]:
            i = idx.get(_week(dt.date.fromisoformat(f["mtime"][:10])))
            if i is not None:
                v[i] += 1
    return v


def signals(p, todos, secs, events, zus, pv, today, plan=None):
    """Was man leicht übersieht. Höchstens drei, das wichtigste zuerst."""
    out = []
    ti = today.isoformat()
    nxt = next((e for e in events if e["start"][:10] >= ti), None)
    # Meine Rolle: Mitarbeit und Expertise auf Abruf gelten nie als vernachlässigt, dort zählen nur Termine, Fristen und Zusagen
    rolle = p.get("rolle") or ""
    if nxt and not nxt.get("prep"):
        days = (dt.date.fromisoformat(nxt["start"][:10]) - today).days
        if days <= 3:
            out.append({"k": "prep", "t": "Termin %s ohne Vorbereitung" % ("heute" if days == 0 else "morgen" if days == 1 else "in %d Tagen" % days),
                        "s": nxt["title"], "act": "prep", "arg": nxt["key"], "label": "Vorbereiten lassen"})
    over = [t for t in todos if tasks.late(t, ti)]
    if over:
        out.append({"k": "due", "t": "%d %s mit Frist vorbei" % (len(over), "Aufgabe" if len(over) == 1 else "Aufgaben"),
                    "s": over[0]["text"][:90], "act": "", "arg": "", "label": ""})
    late = [x for x in (plan or {}).get("checks") or [] if x["kind"] in ("late", "finish")]
    if late:
        out.append({"k": "plan", "t": "Projektplan: %s" % ("Termin überschritten" if late[0]["kind"] == "late" else "Paket abhaken?"), "s": late[0]["text"],
                    "act": "planOpen", "arg": late[0]["id"], "label": "Im Plan ansehen"})
    if (plan or {}).get("suggestions"):
        n = plan["suggestions"]
        out.append({"k": "plansug", "t": "%d %s für den Projektplan" % (n, "Vorschlag" if n == 1 else "Vorschläge"), "s": "Übernehmen oder verwerfen, vorher ändert sich nichts.",
                    "act": "planOpen", "arg": "suggestions", "label": "Ansehen"})
    mine = [z for z in zus if z.get("mine") and z.get("since") and z["since"] < (today - dt.timedelta(days=14)).isoformat()]
    if mine:
        out.append({"k": "zus", "t": "Zusage seit über zwei Wochen offen", "s": "%s (an %s)" % (mine[0]["text"][:80], mine[0]["person"]),
                    "act": "", "arg": "", "label": ""})
    last = max([s["date"] for s in secs] + [p.get("mtime") or ""] or [""])
    if p.get("group") == "active" and rolle not in ("mitarbeit", "experte") and last and last < (today - dt.timedelta(days=21)).isoformat():
        out.append({"k": "still", "t": "Seit drei Wochen still", "s": "Letzte Spur am %s.%s." % (last[8:10], last[5:7]),
                    "act": "wpStatus", "arg": "Pausiert", "label": "Pausieren"})
    if rolle not in ("mitarbeit", "experte") and sum(pv[-4:]) >= 2 * max(1, sum(pv[-8:-4])) and sum(pv[-4:]) >= 8:
        out.append({"k": "up", "t": "Viel Bewegung in den letzten Wochen", "s": "Mehr als doppelt so viel wie im Monat davor.",
                    "act": "", "arg": "", "label": ""})
    return out[:3]


DONE_RE = re.compile(r"^\s*[-*+] \[[xX]\]\s+(.+?)\s*✅\s*(\d{4}-\d{2}-\d{2})", re.M)


def erledigte(text):
    """Abgehakte Aufgaben mit Erledigt-Datum aus einer Notiz, neueste zuerst (für den Verlauf)."""
    L = [{"d": m.group(2), "t": c.clean_md(c.MARK_RE.sub("", m.group(1)))} for m in DONE_RE.finditer(text) if c.valid_iso(m.group(2))]
    return sorted((x for x in L if x["t"]), key=lambda x: x["d"], reverse=True)


def project_plan_of(vault, name):
    """Kurzfassung des Projektplans für den Schreibtisch und der Pfad seiner Datei. Ohne Datenbank (None, "")."""
    try:
        k = kern_of(vault)
        if not k:
            return None, ""
        with k:
            s = project_plan.short(k, name)
            rel = next((r[0] for r in k.db.execute("SELECT s.pfad FROM spiegel s WHERE s.ref_id = ?", ("plan-" + s["project_id"],))), "") if s else ""
            return dict(s, file=rel) if s else None, rel
    except Exception as ex:      # der Schreibtisch zeigt sich auch ohne Plan
        print("Projektplan:", ex)
        return None, ""


def view(vault: Path, cfg, name, ui, last_visit, me=()):
    p = project(name)
    name = p["name"]        # auch wenn die Seite noch unter dem früheren Namen aufgerufen wird
    today = dt.date.today()
    main_rel = p["path"]
    text = c.read(vault / main_rel) or ""
    files = files_tree(vault, p["dir"]) if p.get("is_dir") else [{"rel": main_rel, "name": Path(main_rel).name, "dir": False, "depth": 0,
                                                                  "ext": "md", "mtime": p.get("mtime", "") + "T00:00", "size": 0}]
    notes = notes_of(vault, p["dir"]) if p.get("is_dir") else []
    related = related_notes(vault, p)
    secs = daily_sections(p, 40)
    evs = [e for e in (ui.get("todays") or []) + (ui.get("upcoming") or []) + (ui.get("upcoming_p") or []) if e.get("project") == name]
    seen, events, rules = set(), [], c.meeting_rules(cfg)[0]
    for e in sorted(evs, key=lambda e: e["start"]):
        if e["key"] not in seen and e["end"] >= dt.datetime.now().isoformat(timespec="minutes"):
            seen.add(e["key"])
            events.append({k: e.get(k) for k in ("key", "title", "start", "end", "loc", "persons", "kunde", "note")} | {"ignored": bool(c.optional_rules(e["title"], rules)), "prep": bool(e.get("prep")), "prep_path": (e.get("prep") or {}).get("path") if isinstance(e.get("prep"), dict) else None})
    kd = next((k for k in ui.get("kunden") or [] if k["name"] == p.get("kunde")), {}) if p.get("kunde") else {}
    zus = []
    verein = [v for v in kd.get("vereinbart") or []][:8]
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    pi = ix.find(name, "projekt") if ix else None
    if pi:
        # Workplace ab 2.0: Zusagen und Entscheidungen genau dieses Projekts
        pv_ = ix.project_view(pi["rel"])
        zus = [{"mine": t["mine"], "person": ", ".join(ix.promise_people(t)), "people": ix.promise_people(t), "text": t["text"], "due": t["due"],
                "since": t.get("since"), "src": t["path"], "path": t["path"], "line": t["line"], "raw": t["raw"]} for t in pv_["zusagen"]]
        verein = [{"t": d_["text"], "d": neu._de_iso(d_["datum"]), "kind": "entscheidung"} for d_ in pv_["entscheidungen"]][:8]
    ppl = wp_people(p) if c.WORKPLACE and c.LAST.get("ix") else kunde_people(vault, p["kunde"], me) if p.get("kunde") else {"people": [{"name": n, "funktion": "", "inst": "", "src": "projekt", "project": name, "known": False, "roles": []} for n in p.get("kontakte") or []], "codes": []}
    row = lambda t: {f: t.get(f) for f in ("id", "text", "path", "line", "raw", "due", "sched", "source", "col", "tid")}
    if ix and ix.cards is not None:         # was andere machen und was zugesagt ist, steht unter Zusagen
        todos = [row(t) for t in ix.cards if pi and t["project_id"] == pi["fm"].get("id") and not t["promise"]]
    else:
        todos = [row(t) for t in ui.get("boardT") or [] if t.get("project") == name]
    plan, plan_file = project_plan_of(vault, name)
    pv = pulse(vault, p, secs, notes, files, today)
    lv = last_visit or ""
    since = {"files": [f for f in files if not f["dir"] and lv and f["mtime"] > lv and f["rel"] != plan_file][:8],
             "secs": [s for s in secs if lv and s["date"] > lv[:10]][:5],
             "at": lv}
    # Gespräche und Artefakte stehen als Notiz im Verlauf, die Hauptnotiz gar nicht. Alle anderen Dateien, auch Notizen in „Dokumente“, zählen als Datei.
    in_notes = {n["rel"] for n in notes} | {main_rel, plan_file}        # der Projektplan ist ein Export der Datenbank, keine neue Unterlage
    timeline = [{"d": s["date"], "t": s["h"].lstrip("! ") or "Daily Note", "k": "daily", "rel": s["path"]} for s in secs] + \
               [{"d": n["date"], "t": n["title"], "k": n["kind"], "rel": n["rel"]} for n in notes[:40] + [n for n in related if n["kind"] != "prep"][:20]] + \
               [{"d": e["start"][:10], "t": e["title"], "k": "termin", "key": e["key"]} for e in events[:6]] + \
               [{"d": f["mtime"][:10], "t": f["name"], "k": "datei", "rel": f["rel"]} for f in sorted((f for f in files if not f["dir"] and f["rel"] not in in_notes), key=lambda f: f["mtime"], reverse=True)[:40]]
    timeline += [{"d": x["d"], "t": x["t"], "k": "erledigt", "rel": main_rel} for x in erledigte(text)[:8]] + \
                [{"d": t["due"], "t": t["text"], "k": "frist", "rel": t["path"]} for t in sorted((t for t in todos if t.get("due")), key=lambda t: t["due"])[:5]]
    timeline += [{"d": m["reached_on"] or m["due_on"], "t": m["name"], "k": "meilenstein", "done": bool(m["reached_on"]), "id": m["id"]}
                 for m in (plan or {}).get("milestones") or [] if m["reached_on"] or m["due_on"]]
    timeline.sort(key=lambda x: x["d"], reverse=True)
    # Eckdaten für den Kopf: seit wann, letzter Kontakt, nächste Frist
    marks = [s["date"] for s in secs] + [n["date"] for n in notes] + [f["mtime"][:10] for f in files if not f["dir"] and f.get("mtime")]
    seit = min([x for x in marks if x] + [str((c.frontmatter(text)[0] or {}).get("erstellt") or "")[:10] or "9999"])
    contact = [s["date"] for s in secs if s.get("own", True)] + [n["date"] for n in notes if n["kind"] == "gespraech"]
    dues = sorted([(t["due"], t["text"], "aufgabe") for t in todos if t.get("due")] + [(z["due"], z["text"], "zusage") for z in zus if z.get("due")])
    facts = {"seit": "" if seit == "9999" else seit, "kontakt": max(contact) if contact else "",
             "frist": {"d": dues[0][0], "t": dues[0][1][:80], "k": dues[0][2]} if dues else None}
    recent_docs = sorted((f for f in files if not f["dir"] and f["rel"] != plan_file), key=lambda f: f["mtime"], reverse=True)[:6]
    return {"name": name, "title": p.get("title") or name, "kunde": p.get("kunde") or "", "status": p.get("status"), "phase": p.get("phase"), "paused": p.get("paused"), "group": p.get("group"),
            "label": label_of(vault, p["path"]),
            "rolle": c.projekt_rolle(c.frontmatter(text)[0] or {}),
            "path": main_rel, "dir": p["dir"], "is_dir": p.get("is_dir"), "tags": p.get("tags", [])[:6], "kontakte": p.get("kontakte") or [],
            "pin": pin_of(vault, name, text), "files": files, "notes": notes, "related": related, "changed": _changed(vault, main_rel), "secs": secs, "highlights": highlights(vault, p, secs, notes + related, today), "events": events, "todos": todos,
            "zus": zus, "vereinbart": verein, "people": ppl["people"], "codes": ppl.get("codes", []), "kunde_art": ppl.get("kunde_art", ""),
            "pulse": pv, "since": since, "timeline": timeline[:120], "recent": recent_docs,
            "signals": signals(p, todos, secs, events, zus, pv, today, plan), "plan": plan, "mtime": p.get("mtime"),
            "links": links_of(text), "facts": facts}


def project_list(ui):
    nxt = {}
    for e in sorted((ui.get("todays") or []) + (ui.get("upcoming") or []) + (ui.get("upcoming_p") or []), key=lambda e: e["start"]):
        if e.get("project") and e["project"] not in nxt and not e.get("optional"):
            nxt[e["project"]] = {"start": e["start"], "title": e["title"]}
    out = []
    for p in projects():
        out.append({"name": p["name"], "title": p.get("title") or p["name"], "kunde": p.get("kunde") or "", "status": p.get("status"), "label": p.get("label", ""), "rolle": p.get("rolle", ""),
                    "group": p.get("group"), "mtime": p.get("mtime"), "open": p.get("open", 0), "next": nxt.get(p["name"]), "health": p.get("health"),
                    "path": p["path"], "dir": p["dir"], "is_dir": p.get("is_dir")})
    out.sort(key=lambda x: x["mtime"] or "", reverse=True)
    return out


def kunden_folders(vault: Path, cfg, known):
    """Kundenordner ohne Projekte (frisch angelegt), damit sie in der Kundenliste erscheinen."""
    root = vault / c.PATHS["projects"]
    out = []
    if not root.is_dir():
        return out
    skip = {x.lower() for x in (cfg.get("app") or {}).get("no_client_folders") or []}
    for top in sorted(root.iterdir(), key=lambda x: x.name.lower()):
        if not top.is_dir() or top.name.startswith(".") or top.name in known or top.name.lower() in skip:
            continue
        if top.name in ("Dokumente", "Gespräche", "Artefakte", "_Archiv", "Gemeinsam") or any(f.name.startswith("! ") for f in top.glob("*.md")):
            continue
        if not any(x.is_dir() and c.main_note(x) for x in top.iterdir()):
            out.append(top.name)
    return out


def wp_link_ersetzen(vault, cfg, rel, alt, neu_name):
    """Prüfung: Verweise auf einen Namen, den es nicht gibt, in dieser Notiz auf einen vorhandenen umstellen."""
    neu_name = clean_name(neu_name)
    if len(alt.strip()) < 2 or len(neu_name) < 2:
        raise c.Conflict("Bitte einen Namen angeben")
    rx = re.compile(r"\[\[(?:[^\]|#]*/)?%s(#[^\]|]*)?(\|[^\]]*)?\]\]" % re.escape(alt.strip()))

    def fn(L):
        out = [rx.sub(lambda m: "[[%s%s%s]]" % (neu_name, m.group(1) or "", m.group(2) or ""), l) for l in L]
        if out == L:
            raise c.Conflict("Der Verweis steht nicht mehr in dieser Notiz")
        return out
    return quellen._edit(vault, cfg, rel, "Verweis berichtigt: %s" % neu_name, fn)


def wp_link_name(vault, cfg, rel, line_no, name):
    """Datenprüfung: setzt einen bekannten Namen in einer Zeile als Verweis [[Name]] (Kopie in den Papierkorb)."""
    name = clean_name(name)
    if len(name) < 2:
        raise c.Conflict("Bitte einen Namen angeben")

    def fn(L):
        i = int(line_no)
        if not (0 <= i < len(L)):
            raise c.Conflict("Zeile nicht gefunden, bitte neu laden")
        parts = re.split(r"(\[\[[^\]]*\]\])", L[i])
        for k, part in enumerate(parts):
            if not part.startswith("[[") and re.search(r"(?<![\w])" + re.escape(name) + r"(?![\w])", part):
                parts[k] = re.sub(r"(?<![\w])" + re.escape(name) + r"(?![\w])", "[[%s]]" % name, part, count=1)
                L[i] = "".join(parts)
                return L
        raise c.Conflict("Name steht nicht mehr in dieser Zeile")
    return quellen._edit(vault, cfg, rel, "Verweis gesetzt: " + name, fn)
