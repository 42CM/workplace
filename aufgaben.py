"""Aufgaben eindeutig machen: jede Aufgabe hat genau eine Heimat-Notiz und eine ID.

Steht dieselbe offene Aufgabe an mehreren Stellen (Daily Note und Projekt, Projekt und Gesprächsnotiz,
mehrere Daily Notes), bleibt sie nur an ihrer Heimat als Aufgabe stehen. Die anderen Zeilen werden zu
Verweisen ohne Kästchen („- ↪ Text → [[Heimat]] 🆔 A-12“). Offene Aufgaben ohne ID bekommen eine aus der
Datenbank (A-123, nie doppelt). Inhalte bleiben Markdown, die Datenbank führt nur das Verzeichnis.

Nichts geht verloren: Vor dem Schreiben liegt jede berührte Datei als Kopie im Papierkorb-Ordner,
„Zurücknehmen“ im Papierkorb stellt alle Dateien wieder her.
"""
import datetime as dt
import os
import re
import unicodedata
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
    for t in out:
        t["ruht"] = t["pdir"] in ruht
    return out


def fuer_datenbank(rows, projekte, personen, spalten=None):
    """Zeilen aus scan() für das Verzeichnis in der Datenbank. projekte: [(id, Pfad der Projektnotiz, Namen)], personen: {name: id}
    (klein geschrieben, auch Zweitnamen), spalten: Board-Zuordnung {„id:A-12“: Spalte}."""
    ordner = {str(pf).rsplit("/", 1)[0]: pid for pid, pf, *_ in projekte if pf and "/" in str(pf)}
    namen = {}
    for pid, pf, *n in projekte:
        for x in [re.sub(r"^!\s*", "", Path(str(pf or "")).stem)] + list(n[0] if n else []):
            namen.setdefault(re.sub(r"\s+", " ", x).strip().casefold(), pid)
    out = []
    for t in rows:
        if not t["tid"]:
            continue
        per = None
        for z, name in re.findall(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]", unicodedata.normalize("NFC", t["raw"])):
            per = personen.get(z.rsplit("/", 1)[-1].strip().casefold()) or personen.get((name or "").strip().casefold())
            if per:
                break
        pid = ordner.get(t["pdir"] or "")
        if not pid and not t["pdir"]:       # Tagesnotiz: Aufgaben unter der Überschrift eines Projekts gehören zu ihm
            pid = next((namen[x] for x in (re.sub(r"\s+", " ", unicodedata.normalize("NFC", b)).strip().casefold() for b in t.get("bezug") or []) if x in namen), None)
        m = re.search(r"⏳\s*(\d{4}-\d{2}-\d{2})", t["raw"])
        out.append({"tid": t["tid"], "path": t["path"], "text": t["text"], "done": not t["open"], "frist": frist(t["raw"]),
                    "geplant": m.group(1) if m else "", "projekt_id": pid, "person_id": per,
                    "spalte": (spalten or {}).get("id:" + t["tid"], "")})
    return out


def verbleib(vault: Path, rows, projekte_weg=()):
    """Antwort für Kern.task_sync: Was geschah mit einer Aufgabe, deren Zeile nicht mehr als Aufgabe gefunden wird?"""
    gleich, texte = {}, {}
    for t in rows:
        if t["tid"] and len(t["key"]) >= MIN_LEN:
            gleich.setdefault(t["key"], set()).add(t["tid"])

    def fn(x):
        tid = "A-%d" % x["nr"]
        if x["pfad"] not in texte:
            try:
                p = c.safe_path(vault, x["pfad"])
                texte[x["pfad"]] = c.read(p) if p.is_file() else ""
            except Exception:
                texte[x["pfad"]] = ""
        for l in texte[x["pfad"]].split("\n"):
            m = c.TID_RE.search(l)
            if m and m.group(1) == tid:
                if re.search(r"(?<!\S)#archiv\b", l):
                    return "archiviert"
                if REF_RE.match(l):
                    return "ersetzt" if "✅" not in l else "erledigt"
                k = c.TASK_RE.match(l)
                if k and k.group(2) == "-":
                    return "abgesagt"
        if x["projekt_id"] in projekte_weg:     # mit dem Projekt in den Papierkorb gewandert, kommt mit ihm zurück
            return "gelöscht"
        key = norm("- [ ] " + (x["text"] or ""))
        return "ersetzt" if gleich.get(key, set()) - {tid} else None
    return fn


def finde(vault: Path, cfg, tid, pfad=""):
    """Zeile einer Aufgabe über ihre ID: zuerst in der bekannten Notiz, sonst in allen."""
    if pfad:
        try:
            p = c.safe_path(vault, pfad)
            for t in (zeilen(c.read(p), pfad) if p.is_file() else []):
                if t["tid"] == tid:
                    return t
        except Exception:
            pass
    return next((t for t in scan(vault, cfg) if t["tid"] == tid), None)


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
        for g in T:
            for t in g[1:]:
                union(nr[id(g[0])], nr[id(t)])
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
        if not h or t["kind"] != "daily" or not _passt(h, t) or (t["path"], t["line"]) in grouped or len(projekte[t["key"]]) != 1:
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


def _kkey(t):
    return ("id:" + t["tid"]) if t.get("tid") else t["path"] + "|" + t["text"]


def apply(vault: Path, cfg, task_ids, kanban_map=None):
    """Plan neu berechnen (nie dem Browser vertrauen) und umsetzen. task_ids(rows) liefert neue IDs aus der Datenbank.
    kanban_map: Board-Spalten (Schlüssel „id:A-12“ oder „Pfad|Text“); die Spalte wandert mit zur ID bzw. Heimat."""
    p = plan(vault, cfg)
    heim = {(g["home"]["path"], g["home"]["line"]) for g in p["groups"]}
    ohne = [t for t in p["ohne_id"] if (t["path"], t["line"]) not in heim]
    need = [g["home"] for g in p["groups"] if not g["home"]["tid"] and not g["done"]] + ohne
    ids = task_ids([(t["path"], t["text"]) for t in need]) if need else []
    new_tid = {(t["path"], t["line"]): tid for t, tid in zip(need, ids)}
    edits = {}            # path -> {line: (expected_raw, new_raw)}
    km, moved = kanban_map or {}, {}

    def carry(src_list, tid):
        if not tid:
            return
        for t in src_list:
            col = km.get(_kkey(t)) or km.get(t["path"] + "|" + t["text"])
            if col and "id:" + tid not in km:
                moved["id:" + tid] = col
                return

    def put(t, new):
        if new != t["raw"]:
            edits.setdefault(t["path"], {})[t["line"]] = (t["raw"], new)

    for g in p["groups"]:
        h = g["home"]
        tid = h["tid"] or new_tid.get((h["path"], h["line"]))
        if not g["done"]:
            nh = h["raw"] if h["tid"] else _add_tid(h["raw"], tid)
            put(h, _merge_dates(nh, g["refs"]))
        for r in g["refs"]:
            put(r, _ref_line(r["raw"], h, tid, g["done"], r["path"] == h["path"]))
        if not g["done"]:
            carry([h] + g["refs"], tid)
    for t in ohne:
        put(t, _add_tid(t["raw"], new_tid[(t["path"], t["line"])]))
        carry([t], new_tid[(t["path"], t["line"])])
    if not edits:
        return {"changed": 0, "files": 0, "summary": summary(p), "kanban": {}}
    folder = neu._trash_dir(vault, cfg, "Aufgaben aufgeräumt")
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
            f = neu._keep_copy(vault, folder, rel)
            c.write_text(pth, ("\r\n" if crlf else "\n").join(new), bom)
            copies.append({"file": f, "path": rel})
            restore.append({"file": f, "path": rel, "after": neu.file_hash(pth)})
            n += ok
    neu._write_record(folder, {"action": "quellen", "label": "Aufgaben aufgeräumt",
                               "when": dt.datetime.now().isoformat(timespec="seconds"),
                               "changes": [], "skipped": skipped, "copies": copies, "restore": restore,
                               "undone": None, "error": None})
    return {"changed": n, "files": len(copies), "skipped": len(skipped), "trash": folder.name,
            "summary": summary(p), "ids": len(ids), "kanban": moved}
