"""Aufgaben eindeutig machen: jede Aufgabe hat genau eine Heimat-Notiz und eine ID.

Steht dieselbe offene Aufgabe an mehreren Stellen (Daily Note und Projekt, Projekt und Gesprächsnotiz,
mehrere Daily Notes), bleibt sie nur an ihrer Heimat als Aufgabe stehen. Die anderen Zeilen werden zu
Verweisen ohne Kästchen („- ↪ Text → [[Heimat]] 🆔 A-12“). Eine neue Zeile ohne ID wird einmal in die Datenbank
übernommen und bekommt ihre Nummer (A-123, nie doppelt). Danach gilt die Datenbank, siehe tasks_note.py.

Nichts geht verloren: Vor dem Schreiben liegt jede berührte Datei als Kopie im Papierkorb-Ordner,
„Zurücknehmen“ im Papierkorb stellt alle Dateien wieder her.
"""
import datetime as dt
import os
import re
from pathlib import Path

import cockpit as c
import daten
import neu
import project_status

SKIP_DIRS = {"Dokumente", "Artefakte", "_Archiv", "node_modules", ".git", "Sicherungen"}
MIN_LEN = 12          # kurze Aufgaben („Anrufen“) nie zusammenlegen
RANK = {"haupt": 0, "projekt": 1, "gespraech": 2, "sonst": 3, "daily": 4}
REF_RE = re.compile(r"^\s*[-*]\s+↪\s")
DATE_MARK = re.compile(r"\s*(📅|⏳)\s*(\d{4}-\d{2}-\d{2})")


def norm(raw):
    """Wortlaut ohne Haken, Datumszeichen, ID, Links und Schlagworte."""
    m = c.TASK_RE.match(raw or "")
    t = m.group(4) if m else (raw or "")
    t = re.sub(r"(⏳|📅|✅|❌|🆔|➕|🛫)\s*\S+", " ", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"(?<!\S)#\S+", " ", t)
    return re.sub(r"\W+", " ", t).strip().casefold()


def _kind(rel):
    P = c.PATHS
    if rel.startswith(P.get("daily", "\0") + "/"):
        return "daily", None
    if rel.startswith(P.get("projects", "\0") + "/"):
        parts = rel.split("/")
        name = parts[-1]
        if len(parts) >= 3 and parts[-2] == "Gespräche":
            return "gespraech", "/".join(parts[:-2])
        d = "/".join(parts[:-1])
        if name.startswith("! ") or name[:-3] in (parts[-2], "_" + parts[-2], "index", "Index", "README"):
            return "haupt", d
        return "projekt", d
    return "sonst", None


def _ziele(line):
    """Mögliche Projektnamen des ersten Verweises einer Zeile: Dateiname ohne Pfad und „! “."""
    m = re.search(r"\[\[([^\]|#]+)", line)
    return [re.sub(r"^!\s*", "", m.group(1).rsplit("/", 1)[-1].strip())] if m else []


def zeilen(text, rel, kind=None, pdir=None):
    """Aufgabenzeilen einer Notiz mit allem, was sie von gleich lautenden unterscheidet (Oberpunkt, Überschrift, Tag)."""
    if kind is None:
        kind, pdir = _kind(rel)
    out, skip, fence, kapitel = [], c.fm_offset(text), False, []
    bezug, fest = [], True       # Daily Note: Projekt des Abschnitts (Überschrift oder Zeile „Projekt: [[…]]“)
    ueber = []          # offene Ebenen (Einzug, Wortlaut) für den Oberpunkt, mit oder ohne Kästchen
    kommt = kind == "daily" and _tag({"path": rel}) > dt.date.today().isoformat()
    for i, line in enumerate(text.split("\n")):
        if i < skip:
            continue
        line = line[:-1] if line.endswith("\r") else line
        if line.strip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence or not line.strip():
            continue
        if kind == "daily":
            if re.match(r"##\s", line):
                fest = "[[" in line
                bezug = _ziele(line) if fest else [line[2:].strip()]
            elif not fest and re.match(r"\s*(?:\*\*)?Projekt(?:\*\*)?\s*:\s*(?:\*\*)?\s*\[\[", line):
                bezug, fest = bezug + _ziele(line), True
        titel = re.match(r"(#{1,6})\s", line)
        if titel or re.match(r"\*\*[^*]+\*\*:?\s*$|[^\s\-*+>|\d][^|]*:\s*$", line):      # Überschrift, fette Zeile oder „Los Nord:“
            tiefe = len(titel.group(1)) if titel else 7
            kapitel = [k for k in kapitel if k[0] < tiefe] + [(tiefe, norm(line))]
            ueber = []
            continue
        ein = len(re.match(r"\s*", line.expandtabs(4)).group(0))
        while ueber and ueber[-1][0] >= ein:
            ueber.pop()
        ober = " › ".join(u[1] for u in ueber)
        m = c.TASK_RE.match(line)
        if m or re.match(r"\s*(?:[-*+]|\d+[.)])\s", line):
            ueber.append((ein, norm(line)))
        if not m or m.group(2) == "-":
            continue
        content = m.group(4)
        if not c.MARK_RE.sub("", content).strip():      # leeres Kästchen aus einer Vorlage ist keine Aufgabe
            continue
        if re.search(r"(?<!\S)#archiv\b", content):
            continue
        tid = c.TID_RE.search(content)
        out.append({"path": rel, "line": i + 1, "raw": line, "open": m.group(2) == " ",
                    "tid": tid.group(1) if tid else None, "key": norm(line), "kind": kind, "pdir": pdir,
                    "ober": ober, "abschnitt": " › ".join(k[1] for k in kapitel), "kommt": kommt, "bezug": bezug,
                    "text": c.clean_md(c.MARK_RE.sub("", content)).strip()})
    return out


PROMISES = "neue zusagen"           # heading in the note „… Tagesbriefing.md“


def scan(vault: Path, cfg):
    """Alle Aufgabenzeilen, die work/place als Aufgaben zeigt: Projekt-Hauptnotizen, Gesprächsnotizen, Daily Notes.
    Checklisten in Vorlagen und anderen Projektnotizen bleiben unberührt."""
    trash = neu.trash_rel(cfg)
    out, ruht, records = [], set(), daten.project_records(vault) if c.WORKPLACE else {}
    for key in ("projects", "daily"):
        sub = c.PATHS.get(key)
        root = vault / sub if sub else None
        if not root or not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            reld = Path(dirpath).relative_to(vault).as_posix()
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS
                           and (reld + "/" + d) != trash]
            for fn in filenames:
                if not fn.endswith(".md"):
                    continue
                rel = reld + "/" + fn
                text = c.read(Path(dirpath) / fn)
                kind, pdir = _kind(rel)
                if kind == "projekt" and "typ: projekt" in text[:2000] and c.main_note(Path(dirpath)) == Path(dirpath) / fn:
                    kind = "haupt"                  # Ordner umbenannt, die Notiz heißt noch wie vorher
                if kind in ("projekt", "sonst"):    # wie die Aufgaben-Seite: Projekt-Hauptnotiz, Gesprächsnotizen, Daily Notes
                    continue
                fm = c.frontmatter(text)[0]
                if kind == "haupt" and project_status.group((records.get(str(fm.get("id"))) or {}).get("status") or fm.get("phase") or fm.get("status")) in ("done", "paused"):
                    ruht.add(pdir)
                out += zeilen(text, rel, kind, pdir)
    briefs = vault / (c.PATHS.get("cockpit") or "System") / "Briefings"         # promises the morning briefing has found
    for f in sorted(briefs.rglob("*Tagesbriefing.md")) if briefs.is_dir() else []:
        out += [t for t in zeilen(c.read(f), f.relative_to(vault).as_posix(), "daily", None) if PROMISES in t["abschnitt"].split(" › ")]
    for t in out:
        t["ruht"] = t["pdir"] in ruht
    return out


def _linkable(a, b):
    """Gleicher Wortlaut heißt nur innerhalb eines Projekts oder mit einer Daily Note/Inbox dieselbe Aufgabe.
    Zwei verschiedene Projekte können gleich lautende, aber getrennte Aufgaben haben."""
    if a["pdir"] and b["pdir"]:
        return a["pdir"] == b["pdir"]
    return True


def _order(t):
    return (RANK[t["kind"]], t["path"], t["line"])


def frist(raw):
    m = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})", raw or "")
    return m.group(1) if m else ""


def _tag(t):
    """Datum der Daily Note aus dem Dateinamen."""
    m = re.search(r"\d{4}-\d{2}-\d{2}", t["path"].rsplit("/", 1)[-1])
    return m.group(0) if m else ""


def _merkmale(raw):
    """Was der reine Wortlaut verschluckt und doch zwei Aufgaben unterscheidet."""
    links, ziele = {}, re.findall(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]", raw or "")
    for z, name in ziele:
        links[(name or z.rsplit("/", 1)[-1]).strip().casefold()] = z.rsplit("/", 1)[-1].strip().casefold()
    plan_ = re.search(r"⏳\s*(\d{4}-\d{2}-\d{2})", raw or "")
    ohne = re.sub(r"\[\[[^\]]*\]\]|(?:⏳|📅|✅|❌|🛫|➕)\s*\S+|(?<!\S)#\S+", " ", raw or "")
    return {"frist": frist(raw), "geplant": plan_.group(1) if plan_ else "", "links": links,
            "tags": {x.casefold() for x in re.findall(r"(?<!\S)#([^\s#]+)", raw or "")} - {"hold", "zusage"},
            "art": {x for x in ("hold", "zusage") if re.search(r"(?<!\S)#%s\b" % x, raw or "")},      # geparkt, zugesagt
            "zeichen": sorted(re.findall(r"\w[+#]+(?!\w)|(?<!\w)[+\-−]\d+", ohne))}      # C++ und C#, +5 und -5


def _passt(a, b):
    """Können diese beiden Zeilen dieselbe Aufgabe sein? Im Zweifel nein: eine doppelte Zeile stört wenig,
    eine zusammengelegte fremde Aufgabe geht unter."""
    if not _linkable(a, b):
        return False
    x, y = _merkmale(a["raw"]), _merkmale(b["raw"])
    if any(x[k] and y[k] and x[k] != y[k] for k in ("frist", "geplant")) or x["zeichen"] != y["zeichen"] or x["art"] != y["art"]:
        return False
    if not (x["tags"] <= y["tags"] or y["tags"] <= x["tags"]):
        return False
    if any(y["links"].get(n, z) != z for n, z in x["links"].items()):
        return False
    oa, ob = a.get("ober") or "", b.get("ober") or ""
    if a["path"] == b["path"]:                      # in einer Notiz trennen Oberpunkt und Überschrift
        if oa != ob or (a.get("abschnitt") or "") != (b.get("abschnitt") or ""):
            return False
    elif oa and ob and oa != ob:
        return False
    if a.get("ruht") != b.get("ruht") and "daily" in (a["kind"], b["kind"]):      # pausierte Projekte zeigt das Board nicht
        return False
    if a["path"] != b["path"] and (a.get("kommt") or b.get("kommt")):             # Daily Note eines künftigen Tages
        return False
    x, y = a["key"], b["key"]
    return x == y or (min(len(x), len(y)) >= MIN_LEN and (x in y or y in x))


def gruppen(L):
    """Teilt gleich lautende Aufgaben in Gruppen, die sicher zusammengehören. Passt eine Zeile zu mehreren,
    die untereinander nicht passen (Daily Note ohne Frist, zwei Projekte), bleibt sie für sich."""
    n = len(L)
    P = [[i == j or _passt(L[i], L[j]) for j in range(n)] for i in range(n)]
    klar = []
    for i in range(n):
        N = [j for j in range(n) if P[i][j]]
        klar.append(all(P[x][y] for x in N for y in N))
    out, wo = [], {}
    for i in range(n):
        j = next((j for j in range(i) if klar[i] and klar[j] and P[i][j]), None)
        if j is None:
            wo[i] = len(out)
            out.append([L[i]])
        else:
            wo[i] = wo[j]
            out[wo[j]].append(L[i])
    return out


def plan(vault: Path, cfg, rows=None):
    rows = rows if rows is not None else scan(vault, cfg)
    opn = [t for t in rows if t["open"]]
    # Gruppen: gleicher Wortlaut (verknüpfbar) oder gleiche ID
    parent = list(range(len(opn)))
    nr = {id(t): i for i, t in enumerate(opn)}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        a, b = find(i), find(j)
        if a != b:
            parent[b] = a

    by_key, by_tid = {}, {}
    for i, t in enumerate(opn):
        if len(t["key"]) >= MIN_LEN:
            by_key.setdefault(t["key"], []).append(t)
        if t["tid"]:
            by_tid.setdefault(t["tid"], []).append(i)
    getrennt = 0
    for L in by_key.values():
        T = gruppen(L)
        getrennt += len(T) - 1
        for g in T:         # zwei Nummern sind zwei Aufgaben: gleicher Wortlaut wird dann nur vorgeschlagen (task_match), nie still zusammengelegt
            home = next((t for t in g if t["tid"]), g[0])
            for t in g:
                if t is not home and t["tid"] in (None, home["tid"]):
                    union(nr[id(home)], nr[id(t)])
    kollision, doppelt_id = [], 0        # gleiche ID an verschiedenen Aufgaben: die erste behält sie, die anderen bekommen eine neue
    for L in by_tid.values():
        T = gruppen(sorted((opn[i] for i in L), key=_order))
        for g in T:
            for t in g[1:]:
                union(nr[id(g[0])], nr[id(t)])
        doppelt_id += len(T) - 1
        kollision += [t for g in T[1:] for t in g]
    groups = {}
    for i in range(len(opn)):
        groups.setdefault(find(i), []).append(opn[i])
    out = []
    for G in groups.values():
        if len(G) < 2 or not all(_passt(x, y) for n, x in enumerate(G) for y in G[:n]):
            continue
        G.sort(key=_order)
        if all(t["kind"] == "daily" for t in G):       # nur in Daily Notes: Heimat ist der jüngste Tag, dort arbeitest du weiter
            G.sort(key=lambda t: (_tag(t), t["path"], -t["line"]), reverse=True)
        out.append({"home": G[0], "refs": G[1:], "done": False})
    # Widerspruch: im Projekt erledigt, in der Daily Note noch offen → Daily-Zeile wird Verweis „erledigt“.
    # Nur wenn es genau ein Projekt gibt und der Haken nicht älter ist als die Daily Note (sonst ist es ein neuer Durchgang).
    done_by_key, projekte = {}, {}
    for t in rows:
        if t["kind"] == "daily" or len(t["key"]) < MIN_LEN:
            continue
        projekte.setdefault(t["key"], set()).add(t["pdir"])
        if t["open"]:
            done_by_key[t["key"]] = None
        elif t["key"] not in done_by_key or (done_by_key[t["key"]] and _erledigt(t) > _erledigt(done_by_key[t["key"]])):
            done_by_key[t["key"]] = t
    grouped = {(r["path"], r["line"]) for g in out for r in [g["home"]] + g["refs"]}
    for t in opn:
        h = done_by_key.get(t["key"])
        if not h or t["kind"] != "daily" or (t["tid"] and t["tid"] != h["tid"]) or not _passt(h, t) or (t["path"], t["line"]) in grouped or len(projekte[t["key"]]) != 1:
            continue
        am, tag, ft, fh = _erledigt(h), _tag(t), frist(t["raw"]), frist(h["raw"])
        if not am or not tag or am < tag or (ft and (ft > am or (fh and fh != ft))):
            continue
        out.append({"home": h, "refs": [t], "done": True})
        grouped.add((t["path"], t["line"]))
    refs = {(r["path"], r["line"]) for g in out for r in g["refs"]}
    kol = {(t["path"], t["line"]) for t in kollision}
    for g in out:
        if (g["home"]["path"], g["home"]["line"]) in kol and not g["done"]:
            g["home"]["tid"] = None      # diese ID gehört einer anderen Aufgabe, die Heimat bekommt eine neue
    ohne = [t for t in opn if (not t["tid"] or (t["path"], t["line"]) in kol) and (t["path"], t["line"]) not in refs]
    out.sort(key=lambda g: (g["home"]["path"], g["home"]["line"]))
    return {"groups": out, "ohne_id": ohne, "offen": len(opn), "getrennt": getrennt, "kollision": doppelt_id}


def _erledigt(t):
    m = re.search(r"✅\s*(\d{4}-\d{2}-\d{2})", t["raw"])
    return m.group(1) if m else ""


def summary(p):
    return {"doppelt": len(p["groups"]), "verweise": sum(len(g["refs"]) for g in p["groups"]),
            "ohne_id": len(p["ohne_id"]), "offen": p["offen"], "kollision": p.get("kollision", 0)}


def view(p, limit=400):
    """Für die Vorschau in der App: was wird zur Heimat, was wird Verweis."""
    sl = lambda t: {k: t[k] for k in ("path", "line", "text", "kind", "tid")}
    return {"summary": summary(p), "groups": [{"home": sl(g["home"]), "refs": [sl(r) for r in g["refs"]], "done": g["done"]}
                                               for g in p["groups"][:limit]]}


def _ref_line(raw, home, tid, done, same_file):
    m = c.TASK_RE.match(raw)
    indent = re.match(r"\s*", raw).group(0)
    bullet = m.group(1).strip()[:1] if m else "-"
    text = re.sub(r"\s+", " ", c.MARK_RE.sub("", m.group(4) if m else raw)).strip()
    target = "siehe oben" if same_file else "[[%s]]" % Path(home["path"]).stem
    return "%s%s ↪ %s → %s%s%s" % (indent, bullet, text, target, " ✅ erledigt" if done else "", (" 🆔 " + tid) if tid else "")


def _add_tid(raw, tid):
    """ID ans Zeilenende; eine vorhandene (doppelt vergebene) ID wird ersetzt."""
    return re.sub(r"\s*🆔\s*[A-Za-z0-9_-]+", "", raw).rstrip() + " 🆔 " + tid


def _merge_dates(home_raw, refs):
    """Hat nur eine Kopie ein Datum (📅/⏳) oder ein Schlagwort, wandert es an die Heimat."""
    have = {m.group(1) for m in DATE_MARK.finditer(home_raw)}
    add = ""
    for r in refs:
        for x in re.findall(r"(?<!\S)#[^\s#]+", r["raw"]):
            if x.casefold() not in (home_raw + add).casefold().split():
                add += " " + x
        for m in DATE_MARK.finditer(r["raw"]):
            if m.group(1) not in have:
                have.add(m.group(1))
                add += " %s %s" % (m.group(1), m.group(2))
    if not add:
        return home_raw
    tid = re.search(r"\s*🆔\s*[A-Za-z0-9_-]+\s*$", home_raw)
    if tid:
        return home_raw[:tid.start()] + add + tid.group(0)
    return home_raw.rstrip() + add


def apply(vault: Path, cfg, create, fill, rests=lambda t: True, rows=None, may=lambda t: True):
    """Plan berechnen und umsetzen. create(Zeile, Wortlaut) legt die Aufgabe an und gibt ihre Nummer, fill(Nummer, Wortlaut) ergänzt ein Datum,
    das nur eine Kopie hatte. rests(Zeile) ist falsch, solange jemand in der Notiz schreibt: Diese Gruppe kommt beim nächsten Mal dran.
    may(Zeile) ist falsch, wenn die Zeile nicht aus work/place kommt. Was dann die Datenbank ändern würde, bleibt liegen und steht unter „asks“."""
    p = plan(vault, cfg, rows)
    p["groups"] = [g for g in p["groups"] if all(rests(t) for t in [g["home"]] + g["refs"])]
    p["ohne_id"] = [t for t in p["ohne_id"] if rests(t)]
    heim_alle, asks = {(g["home"]["path"], g["home"]["line"]) for g in p["groups"]}, []

    def quiet_group(g):
        """Ändert diese Gruppe nichts an der Datenbank, oder kommt sie aus work/place?"""
        h = g["home"]
        if g["done"] or any(may(t) for t in [h] + g["refs"]) or (h["tid"] and _merge_dates(h["raw"], g["refs"]) == h["raw"]):
            return True
        asks.append(next((t for t in g["refs"] if _merge_dates(h["raw"], [t]) != h["raw"]), g["refs"][0]) if h["tid"] else h)
        return False
    p["groups"] = [g for g in p["groups"] if quiet_group(g)]
    asks += [t for t in p["ohne_id"] if (t["path"], t["line"]) not in heim_alle and not may(t)]
    p["ohne_id"] = [t for t in p["ohne_id"] if (t["path"], t["line"]) not in heim_alle and may(t)]
    heim = {(g["home"]["path"], g["home"]["line"]) for g in p["groups"]}
    ohne = [t for t in p["ohne_id"] if (t["path"], t["line"]) not in heim]
    edits = {}            # path -> {line: (expected_raw, new_raw)}
    def put(t, new):
        if new != t["raw"]:
            edits.setdefault(t["path"], {})[t["line"]] = (t["raw"], new)

    for g in p["groups"]:
        h = g["home"]
        tid = h["tid"]
        if not g["done"]:
            full = _merge_dates(h["raw"], g["refs"])
            if not tid:
                tid = create(h, full)
            elif full != h["raw"]:
                fill(tid, full)
            put(h, full if h["tid"] else _add_tid(full, tid))
        for r in g["refs"]:
            put(r, _ref_line(r["raw"], h, tid, g["done"], r["path"] == h["path"]))
    for t in ohne:
        put(t, _add_tid(t["raw"], create(t, t["raw"])))
    if not edits:
        return {"changed": 0, "files": 0, "trash": "", "summary": summary(p), "asks": asks}
    import note_steps
    folder = neu._trash_dir(vault, cfg, "Aufgaben übernommen")
    copies, restore, skipped, n = [], [], [], 0
    with c._write_lock:
        for rel, E in sorted(edits.items()):
            pth = c.safe_path(vault, rel)
            lines, bom = neu._read_lines(pth)
            crlf = any(l.endswith("\r") for l in lines)
            lines = [l[:-1] if l.endswith("\r") else l for l in lines]
            new, ok = list(lines), 0
            for ln, (exp, rep) in E.items():
                idx = neu._find(lines, ln, exp)
                if idx is None:            # Datei inzwischen geändert: diese Zeile auslassen
                    skipped.append({"path": rel, "line": ln, "text": exp[:120]})
                    continue
                new[idx] = rep
                ok += 1
            if not ok:
                continue
            f, stamp = neu._keep_copy(vault, folder, rel), pth.stat().st_mtime
            c.write_text(pth, ("\r\n" if crlf else "\n").join(new), bom)
            note_steps.remember(pth.resolve(), stamp, lines, new, pth.stat().st_mtime)
            copies.append({"file": f, "path": rel})
            restore.append({"file": f, "path": rel, "after": neu.file_hash(pth)})
            n += ok
    neu._write_record(folder, {"action": "tasks_read", "label": "Aufgaben aus Notizen übernommen",
                               "when": dt.datetime.now().isoformat(timespec="seconds"),
                               "changes": [], "skipped": skipped, "copies": copies, "restore": restore,
                               "undone": None, "error": None})
    return {"changed": n, "files": len(copies), "skipped": len(skipped), "trash": folder.name, "summary": summary(p), "asks": asks}
