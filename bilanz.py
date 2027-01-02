"""
Arbeitsbilanz: Was wann an welchem Projekt passiert ist. Liest nur, schreibt nie. Die Seite rechnet daraus Kernaussagen,
Zeitbild und Bilanz für Monat, Quartal und Jahr.

Gezählt wird nur, was ein festes Datum hat: Abschnitte der Daily Notes, Gesprächs- und andere Notizen mit Datum, erledigte
Aufgaben mit Erledigt-Datum und Entscheidungen (aus Logbuch, Daily Notes und Gesprächen, siehe landmarks.py). Dokumente zählen nicht mit, weil eine Datei nur ihre letzte
Änderung kennt; sie stünden sonst immer in der jüngsten Zeit. Kalendertermine fehlen, weil der Kalender nur wenige Wochen zurückreicht.

Dokumente stehen daneben als eigene Liste: nur die, die der Nutzer selbst zuletzt gespeichert oder mit der App erstellt oder geändert hat.
Das Änderungsdatum der Datei zählt nie, weil Kopieren und Herunterladen es ebenfalls setzen.
"""
import datetime as dt
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path

import cockpit as c
import daten
import document_author
import document_peek
import landmarks

DOCS = {"pptx", "ppt", "key", "odp", "docx", "doc", "odt", "pages", "rtf", "xlsx", "xls", "ods", "numbers", "pdf"}
SKIP = {"_archiv", "archiv", "node_modules"}
WEEKS = 106             # zwei Jahre, damit auch das Jahr einen Vergleich hat
MADE = {"Von der KI erstellt", "Von der KI geändert", "Übersetzung angelegt", "Folien geordnet"}       # events of file_history that mean work on a document
DONE_RE = re.compile(r"✅\s*(\d{4}-\d{2}-\d{2})")
DATUM = re.compile(r"(\d{4}-\d{2}-\d{2})")
FASSUNG = re.compile(r"[\s_-]*(\(\d+\)|v\d+([.,]\d+)*|fassung\s*\d+|version\s*\d+|final|entwurf\s*\d*|kopie)$", re.I)


def fest(fm, title):
    """Festes Datum einer Notiz aus Name oder Kopf, sonst "". Das Änderungsdatum der Datei zählt hier nicht."""
    for v in (title, fm.get("datum"), fm.get("date"), fm.get("erstellt")):
        m = DATUM.search(str(v or ""))
        if m and c.valid_iso(m.group(1)):
            return m.group(1)
    return ""


def stamm(name):
    """Name ohne Datum und Version: „2026-12-01 Konzept V2“ und „Konzept V3“ sind dasselbe Dokument."""
    s = DATUM.sub("", name).strip(" _-–")
    while True:
        t = FASSUNG.sub("", s).strip(" _-–")
        if t == s or not t:
            return s.lower()
        s = t


def own_names(cfg):
    """Names of the user out of the settings."""
    return [str(n).strip() for n in [*(cfg.get("self_names") or []), (cfg.get("app") or {}).get("user_name")] if str(n or "").strip()]


def maybe_me(editors, own):
    """Names to ask the user about („Bist du das?“), when no document carries one of the own names: at most three, first those that share a word with
    an own name, then the most frequent. Empty as soon as one own name fits. Nothing is assumed, the user decides. A comma separates names in the settings."""
    if any(document_author.is_me(n, own) for n in editors):
        return []
    mine = {w for n in own for w in n.casefold().split()}
    near = lambda n: bool(mine & set(n.casefold().split()))
    return sorted((n for n, k in editors.items() if "," not in n and (near(n) or k >= 3)), key=lambda n: (not near(n), -editors[n], n))[:3]


def worked_on(f, rel, own, made):
    """Day of the last work on a document, "" if it is not known to be work of the user. made: {path: day} of what the app created or changed."""
    who, day = document_author.last_saved(f)
    return max(day if document_author.is_me(who, own) else "", made.get(unicodedata.normalize("NFC", rel), ""))


def made_here(vault):
    """{path: day} of the documents the app created or changed for the user, out of its log."""
    import file_history       # imports neighbours of this module, so only when needed
    return {rel: dt.date.fromtimestamp(max(at)).isoformat() for rel, L in file_history.events(file_history.log_tail(vault)).items()
            if (at := [e["at"] for e in L if e["what"] in MADE and e["at"]])}


def dokumente(vault, projekte, ab, heute, own=(), made=None, editors=None):
    """Dokumente, an denen der Nutzer gearbeitet hat (siehe worked_on), je Dokument nur die neueste Version.
    editors: counts who saved the documents last, see maybe_me."""
    out, made = [], made or {}
    for i, p in enumerate(projekte):
        if not p.get("is_dir"):
            continue
        neu_ = {}
        for root, dirs, names in os.walk(vault / p["dir"], onerror=lambda e: None):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP]
            for nm in names:
                f = Path(root) / nm
                ext = f.suffix.lower().lstrip(".")
                if ext not in DOCS or ext == "pdf" or nm.startswith((".", "~$")):      # a PDF is an output or comes from others, nobody works on it
                    continue
                rel = f.relative_to(vault).as_posix()
                day, key = worked_on(f, rel, own, made), (stamm(f.stem), ext)
                who = document_author.last_saved(f)[0]
                if who and editors is not None:
                    editors[who] += 1
                if ab <= day <= heute and (key not in neu_ or (neu_[key]["d"], neu_[key]["t"]) < (day, f.stem)):
                    neu_[key] = {"d": day, "p": i, "t": f.stem, "x": ext, "r": rel}
        out += neu_.values()
    return shown_names(vault, sorted(out, key=lambda x: x["d"], reverse=True)[:400])


PEEKS = 60              # so many unknown files are opened per analysis, the rest with the next one


def shown_names(vault, docs):
    """„n“ is what a document is called on screen: its file name without date and version, for cryptic names the heading of its first page.
    Without a heading it stays empty and the page names the folder. The file itself keeps its name (t)."""
    left = PEEKS
    for d in docs:
        d["n"] = landmarks.paper_name(d["t"]) or d["t"]
        if document_peek.cryptic(d["t"]):
            f = Path(vault) / d["r"]
            seen = document_peek.known(f)
            if seen is None and left > 0:
                left, seen = left - 1, document_peek.peek(f)
            d["n"] = (seen or {}).get("title") or ""
    return docs


BOOK_ROOT = re.compile(r"^[\d\s._-]*(bücher|buch|buchprojekte|publikationen|books?|publications)$", re.I)
CANDIDATES = {}         # Vault → Zeilen, die die KI noch einordnen soll (server.py)


def books(vault):
    """Bücher zählen wie Projekte: je Ordner unter einem Hauptordner „Bücher“ (auch mit Nummer davor) eines."""
    try:
        return [{"name": f.name, "dir": f.relative_to(vault).as_posix(), "path": "", "is_dir": True, "book": 1}
                for top in sorted(Path(vault).iterdir()) if top.is_dir() and BOOK_ROOT.match(top.name)
                for f in sorted(top.iterdir()) if f.is_dir() and not f.name.startswith((".", "_"))]
    except OSError:
        return []


def _parts(body):
    """Text einer Daily Note in Abschnitte je Hauptüberschrift: [(Überschrift, Text samt Überschrift)]"""
    out = [["", []]]
    for line in body.split("\n"):
        if line.startswith("## "):
            out.append([line[3:].strip(), []])
        out[-1][1].append(line)
    return [(h, "\n".join(L)) for h, L in out if any(x.strip() for x in L)]


_GOAL_HEAD = re.compile(r"^#{2,4}\s+(projekt)?(ziele?|goals?|objectives?)\b", re.I)


def _short_goal(text):
    short = landmarks.headline(text)
    return short if len(short) <= 48 else short[:48].rsplit(" ", 1)[0].rstrip(" ,;:–-") + " …"


def goals_of(body, objective=None):
    """Goal of a project out of its note, for the islands behind the summit: {"text", "goals": [{"t", "s", "done"}]} or None.
    objective: the goal out of the database, None without one. Otherwise read are „Ziel“ on the pin board and a section „Ziel“ or „Ziele“. Nothing is guessed."""
    import workplace       # imports this module's neighbours, so only when needed
    pin, text, points, inside = workplace.read_pin(body)["ziel"] if objective is None else objective, "", [], False
    for line in body.split("\n"):
        s = line.strip()
        if s.startswith("#"):
            if inside:
                break
            inside = bool(_GOAL_HEAD.match(s))
        elif inside and s and s != "---":
            m = re.match(r"^(?:[-*+]|\d+[.)])\s+(\[.\]\s+)?(.+)$", s)
            t = c.clean_md(m.group(2) if m else s).replace("**", "").strip(" *_")
            if m and len(t) > 5:
                points.append({"t": t, "done": (m.group(1) or "").strip().lower() == "[x]"})
            elif not text and len(t) > 5:
                text = t
    text = c.clean_md(pin) or text or (points[0]["t"] if points else "")
    if not text:
        return None
    out = []
    for p in points[:5] or [{"t": text, "done": False}]:
        out.append({"t": _short_goal(p["t"]), "s": "", "done": p["done"]})
    return {"text": landmarks.headline(text), "goals": out}


def plans(vault):
    """The project plans out of the database, {project name: see project_plan.journey}."""
    import workplace
    import project_plan
    if not c.WORKPLACE or not workplace.kern_on(vault):
        return {}
    try:
        return workplace.kern_read(vault, project_plan.journey)
    except Exception as ex:       # the overview works without the plans
        print("Projektpläne:", ex)
        return {}


def plan_marks(i, plan, name, known, start, today):
    """What a plan says about the past, as moments like those out of the notes (see landmarks.collect), plus the facts of the entry at the end.
    "state": done, active (package in progress) or late (milestone or package is overdue). What is still ahead stays in the plan itself."""
    out = []

    def add(kind, x, day, state, weight, people=(), **facts):
        key = landmarks.key_of("plan " + x["id"])
        k = known.get(key) or {}
        if not day or not start <= day <= today or k.get("mark") == "hidden":
            return
        own = k["mark"] if k.get("mark") in landmarks.OWN else ""
        out.append([day, i, kind, x["t"], "plan:%s|%s" % (name, x["id"]), key, weight, int(bool(own or k.get("mark"))), list(people), own, "", "", "", dict(facts, state=state)])

    for m in plan["milestones"]:
        late = not m["on"] and m["due"] and m["due"] < today
        add("milestone", m, m["on"] or (m["due"] if late else ""), "late" if late else "done", 3, due=m["due"], first=m["first"])
    for a in plan["packages"]:
        facts = {f: a[f] for f in ("nr", "tasks", "end", "result", "who")}
        if a["status"] in ("done", "approved"):
            add("package", a, a["on"], "done", 2, [a["who"]], **facts)
        elif a["end"] and a["end"] < today:
            add("package", a, a["end"], "late", 2, [a["who"]], **facts)
        elif a["status"] == "active":
            add("package", a, a["start"] if a["start"] and a["start"] <= today else today, "active", 2, [a["who"]], **facts)
    for g in plan["goals"]:
        if g["done"]:
            add("goal", g, g["on"], "done", 3, value=g["value"])
    return out


def build(vault, notes, cfg, today=None):
    today = today or dt.date.today()
    heute, ab = today.isoformat(), (today - dt.timedelta(days=today.weekday(), weeks=WEEKS)).isoformat()
    P = list(c.LAST.get("projects") or [])
    P += [b for b in books(vault) if b["name"] not in {p["name"] for p in P}]
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    me = {n.lower() for n in (cfg.get("self_names") or [])} | {str((cfg.get("app") or {}).get("user_name") or "").lower()}
    proj = [{"n": p["name"], "k": p.get("kunde") or "", "g": p.get("group") or "", "s": p.get("status") or "", "r": p.get("rolle") or "",
             "z": 1 if p.get("label") == "privat" else 0, **({"b": 1} if p.get("book") else {})} for p in P]
    by_rel = {p["path"]: i for i, p in enumerate(P) if p["path"]}
    by_name = {p["name"]: i for i, p in enumerate(P)}
    planned = plans(vault)
    dirs = sorted(((p["dir"] + "/", i) for i, p in enumerate(P) if p.get("is_dir")), key=lambda x: -len(x[0]))
    leute, items, da = {}, [], set()

    def projekt(rel):
        return by_rel.get(rel, next((i for d, i in dirs if rel.startswith(d)), -1))

    def dazu(d, i, art, text, rel, kont=()):
        d = str(d or "")[:10]
        if not c.valid_iso(d) or not ab <= d <= heute:
            return
        key = (d, i, art, rel, text if art in "eb" else "")     # eine Daily Note zählt je Projekt einmal, Aufgaben und Entscheidungen einzeln
        if key in da:
            return
        da.add(key)
        items.append([d, i, art, str(text or "")[:120], rel, sorted({leute.setdefault(n, len(leute)) for n in kont if n and n.lower() not in me})])

    stem = {}
    for n in notes:
        i = projekt(n["id"])
        if i >= 0:
            stem.setdefault(Path(n["id"]).stem.lower(), i)
            if n["k"] == "projekt":
                stem[Path(n["id"]).stem.lstrip("! ").lower()] = i
    names = [(p["name"].lower(), re.compile(r"(?<!\w)" + re.escape(p["name"].lower()) + r"(?!\w)"), i) for i, p in enumerate(P) if len(p["name"]) >= 6]
    own = {}                # Organisation → ihr Projekt, wenn sie genau eines hat
    for i, p in enumerate(P):
        if p.get("kunde") and p.get("group") != "done":
            own.setdefault(p["kunde"].lower(), []).append(i)

    def verweis(ziel):
        ziel = ziel.split("#")[0]
        i = stem.get(daten.link_target(ziel).lower(), -1)
        return i if i >= 0 or "/" not in ziel else projekt(ziel.strip())

    def gemeint(head, text, sec):
        """Projekte eines Abschnitts: das der Überschrift, sonst Verweise im Text, dann Namen, dann das einzige Projekt des Kunden.
        Bei mehr als drei Projekten bleibt der Abschnitt ohne Zuordnung, er ist dann ein Überblick."""
        if sec and sec["projekt"] in by_rel:
            return [by_rel[sec["projekt"]]]
        L = {verweis(m.group(1)) for m in daten.LINK_RE.finditer(text)} - {-1}
        for t in (head.lower(), text.lower()):
            L = L or {i for n, rx, i in names if n in t and rx.search(t)}
        if not L and sec and sec["org"] in ix.items:
            L = set(own.get(ix.items[sec["org"]]["name"].lower(), []))
            return list(L) if len(L) == 1 else []
        return sorted(L) if len(L) <= 3 else []

    # Daily Notes: im Workplace-Ordner je Abschnitt, sonst über die erkannten Projekte der Notiz
    sources = []            # Textstücke für die Momente (landmarks.py)
    goals = {}              # Projektnummer → Ziel aus der Datenbank, ohne sie aus der Projektnotiz
    records = daten.project_records(vault) if c.WORKPLACE else {}
    if ix:
        tag, secs = {}, {}
        for s in ix.sections:
            secs.setdefault(s["daily"], []).append(s)
        for rel, it in ix.items.items():
            if it.get("typ") != "daily":
                continue
            rest = list(secs.get(rel, []))
            for nr, (head, text) in enumerate(_parts(it["body"])):
                s = rest.pop(0) if head and rest else None
                L = gemeint(head, text, s)
                kont = {ix.items[x]["name"] for x in s["personen"] if x in ix.items} if s else set()
                sources.append(landmarks.Source(rel, nr, text, c.valid_iso(it.get("datum")) or "", L, kont))
                for i in (L or [-1]) if s else ():
                    e = tag.setdefault((s["datum"], i, rel), [s["h"], set()])
                    e[1].update(kont)
        for (d, i, rel), (h, kont) in tag.items():
            dazu(d, i, "t", h, rel, kont)
        for t in ix.tasks:
            m = DONE_RE.search(t["raw"]) if t["done"] else None
            if m:
                dazu(m.group(1), by_rel.get(t["projekt"], -1), "e", c.clean_md(t["text"]), t["path"])
    for n in notes:
        if n["k"] == "projekt" and not n["id"].startswith(c.PATHS["daily"] + "/"):      # Logbuch: nur Zeilen mit eigenem Datum
            fm, text = c.frontmatter(c.read(Path(vault) / n["id"]))
            sources.append(landmarks.Source(n["id"], 0, text, "", [projekt(n["id"])], ()))
            if n["id"] in by_rel:
                goal = goals_of(text, (records.get(str(fm.get("id") or "")) or {}).get("goal"))
                if goal:
                    goals[by_rel[n["id"]]] = goal
        if n.get("db") or n["k"] in ("projekt", "cockpit"):
            continue
        if not ix:
            for d, text in n.get("ok") or []:
                dazu(d, projekt(n["id"]), "e", text, n["id"])
        if n["k"] == "daily":
            if not ix:
                L = [by_name[x] for x in n.get("pj") or [] if x in by_name]
                for i in L or [-1]:
                    dazu(n["d"], i, "t", n["t"], n["id"], n["kont"] if len(L) < 2 else ())
                for nr, (head, text) in enumerate(_parts(c.frontmatter(c.read(Path(vault) / n["id"]))[1])):
                    sources.append(landmarks.Source(n["id"], nr, text, n["d"], gemeint(head, text, None), n["kont"]))
        elif n.get("fd") and not n["id"].startswith((c.PATHS["daily"] + "/", "Inbox/", "System/", "Termine/")):
            i = projekt(n["id"])
            if i >= 0 or n["k"] == "gespraech":
                # Gespräche halten fest, was war. Konzepte und Buchtexte bleiben draußen: Dort beschreiben dieselben Wörter meist Pläne.
                if n["k"] == "gespraech" and not re.search(r"trans[ck]ript", n["id"], re.I):
                    sources.append(landmarks.Source(n["id"], 0, c.frontmatter(c.read(Path(vault) / n["id"]))[1], n["fd"], [i] if i >= 0 else [], n["kont"]))
                dazu(n["fd"], i, "g" if n["k"] == "gespraech" else "n", re.sub(r"^\d{4}-\d{2}-\d{2}\s*[–-]?\s*", "", n["t"]) or n["t"], n["id"], n["kont"])
    known = landmarks.stored(vault)
    editors, own_ = Counter(), own_names(cfg)
    docs = dokumente(Path(vault), P, ab, heute, own_, made_here(Path(vault)), editors)
    marks, CANDIDATES[str(vault)] = landmarks.collect(sources, known, ab, heute, verweis, landmarks.papers(docs, lambda i: P[i]["name"] if P[i].get("book") else ""),
                                                         lambda i: P[i]["name"] + (" (Kunde: %s)" % P[i]["kunde"] if P[i].get("kunde") else "") if i >= 0 else "")
    for m in marks:
        if m[2] == "fork" and m[1] >= 0:
            dazu(m[0], m[1], "b", m[3], m[4], m[8])
        m[8] = sorted({leute.setdefault(n, len(leute)) for n in m[8] if n and n.lower() not in me})
    # Was sich ohne die Notiz nicht verstehen lässt, zählt als Entscheidung mit, wird aber nicht als Moment gezeigt
    marks = [m[:10] + [m[10][:240] if m[10].strip(" .") != m[3] else "", m[11], m[12]] for m in marks if m[13]]
    ahead = {}              # Projektnummer → Projektplan: Was noch kommt, zeigt das Fernrohr
    for name, plan in planned.items():
        i = by_name.get(name, -1)
        if i < 0:
            continue
        if plan["goals"]:       # the project plan knows the goals and whether they are reached
            goals[i] = {"text": landmarks.headline(plan["text"] or (goals.get(i) or {}).get("text") or plan["goals"][0]["t"]),
                        "goals": [dict(g, t=_short_goal(g["t"]), s="") for g in plan["goals"][:5]]}
        ahead[i] = {f: plan[f] for f in ("milestones", "packages", "share", "done", "count")}
        marks += plan_marks(i, plan, name, known, ab, heute)
    for m in marks:
        if len(m) > 13:
            m[8] = sorted({leute.setdefault(n, len(leute)) for n in m[8] if n and n.lower() not in me})
    marks.sort(key=lambda m: m[0])
    others = [it["name"] for it in ix.items.values() if it.get("typ") == "person"] if ix else [x for n in notes for x in n["kont"]]
    items.sort(key=lambda x: x[0])
    return {"proj": proj, "leute": list(leute), "items": items, "docs": docs, "maybe_me": maybe_me(editors, own_), "heute": heute,
            "marks": marks, "goals": goals, "plans": ahead, "store": (Path(vault) / "System" / "kern.db").is_file(), "away": landmarks.away(vault, sources, me, others, ab, heute)}
