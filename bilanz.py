"""
Arbeitsbilanz: Was wann an welchem Projekt passiert ist. Liest nur, schreibt nie. Die Seite rechnet daraus Kernaussagen,
Zeitbild und Bilanz für Monat, Quartal und Jahr.

Gezählt wird nur, was ein festes Datum hat: Abschnitte der Daily Notes, Gesprächs- und andere Notizen mit Datum, erledigte
Aufgaben mit Erledigt-Datum und Entscheidungen im Logbuch. Dokumente zählen nicht mit, weil eine Datei nur ihre letzte
Änderung kennt; sie stünden sonst immer in der jüngsten Zeit. Aus demselben Grund fehlen Kalendertermine: Der Kalender
reicht nur wenige Wochen zurück.
"""
import datetime as dt
import os
import re
from collections import Counter
from pathlib import Path

import cockpit as c
import neu

DOCS = {"pptx", "ppt", "key", "odp", "docx", "doc", "odt", "pages", "rtf", "xlsx", "xls", "ods", "numbers", "pdf"}
SKIP = {"_archiv", "archiv", "node_modules"}
WEEKS = 106             # zwei Jahre, damit auch das Jahr einen Vergleich hat
MASSE = 12              # so viele Dateien eines Projekts mit demselben Änderungstag gelten als kopiert, nicht als bearbeitet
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
    """Name ohne Datum und Fassung: „2026-12-01 Konzept V2“ und „Konzept V3“ sind dasselbe Dokument."""
    s = DATUM.sub("", name).strip(" _-–")
    while True:
        t = FASSUNG.sub("", s).strip(" _-–")
        if t == s or not t:
            return s.lower()
        s = t


def dokumente(vault, projekte, ab, heute):
    """Je Dokument nur die neueste Fassung, mit Datum aus dem Namen oder letzter Änderung."""
    out = []
    for i, p in enumerate(projekte):
        if not p.get("is_dir"):
            continue
        L = []
        for root, dirs, names in os.walk(vault / p["dir"], onerror=lambda e: None):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP]
            for nm in names:
                f = Path(root) / nm
                ext = f.suffix.lower().lstrip(".")
                if ext not in DOCS or nm.startswith((".", "~$")):
                    continue
                try:
                    m = DATUM.search(f.stem)
                    fix = m.group(1) if m and c.valid_iso(m.group(1)) else ""
                    L.append({"d": fix or dt.date.fromtimestamp(f.stat().st_mtime).isoformat(), "fix": bool(fix), "p": i, "t": f.stem, "x": ext,
                              "r": f.relative_to(vault).as_posix()})
                except (OSError, ValueError):
                    continue
        tage = Counter(x["d"] for x in L if not x["fix"])
        neu_ = {}
        for x in sorted(L, key=lambda x: x["d"]):
            if ab <= x["d"] <= heute and (x["fix"] or tage[x["d"]] <= MASSE):
                neu_[(stamm(x["t"]), x["x"])] = {k: x[k] for k in ("d", "p", "t", "x", "r")}
        out += neu_.values()
    return sorted(out, key=lambda x: x["d"], reverse=True)[:400]


def build(vault, notes, cfg, today=None):
    today = today or dt.date.today()
    heute, ab = today.isoformat(), (today - dt.timedelta(days=today.weekday(), weeks=WEEKS)).isoformat()
    P = c.LAST.get("projects") or []
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    me = {n.lower() for n in (cfg.get("self_names") or [])} | {str((cfg.get("app") or {}).get("user_name") or "").lower()}
    proj = [{"n": p["name"], "k": p.get("kunde") or "", "g": p.get("group") or "", "s": p.get("status") or "", "r": p.get("rolle") or "",
             "z": 1 if p.get("label") == "privat" else 0} for p in P]
    by_rel = {p["path"]: i for i, p in enumerate(P)}
    by_name = {p["name"]: i for i, p in enumerate(P)}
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

    # Daily Notes: im Workplace-Ordner je Abschnitt, sonst über die erkannten Projekte der Notiz
    if ix:
        tag = {}
        for s in ix.sections:
            i = by_rel.get(s["projekt"], -1) if s["projekt"] else -1
            e = tag.setdefault((s["datum"], i, s["daily"]), [s["h"], set()])
            e[1].update(ix.items[x]["name"] for x in s["personen"] if x in ix.items)
        for (d, i, rel), (h, kont) in tag.items():
            dazu(d, i, "t", h, rel, kont)
        for d_ in ix.decisions:
            if d_["projekt"] in by_rel:
                d = neu._de_iso(d_["datum"])
                if d > heute:            # ohne Jahr geschrieben und noch nicht gewesen: vom letzten Jahr
                    d = "%d%s" % (int(d[:4]) - 1, d[4:])
                dazu(d, by_rel[d_["projekt"]], "b", d_["text"], d_["path"])
        for t in ix.tasks:
            m = DONE_RE.search(t["raw"]) if t["done"] else None
            if m:
                dazu(m.group(1), by_rel.get(t["projekt"], -1), "e", c.clean_md(t["text"]), t["path"])
    for n in notes:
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
        elif n.get("fd") and not n["id"].startswith((c.PATHS["daily"] + "/", "Inbox/", "System/", "Termine/")):
            i = projekt(n["id"])
            if i >= 0 or n["k"] == "gespraech":
                dazu(n["fd"], i, "g" if n["k"] == "gespraech" else "n", re.sub(r"^\d{4}-\d{2}-\d{2}\s*[–-]?\s*", "", n["t"]) or n["t"], n["id"], n["kont"])
    items.sort(key=lambda x: x[0])
    return {"proj": proj, "leute": list(leute), "items": items, "docs": dokumente(Path(vault), P, ab, heute), "heute": heute}
