"""Ergänzungen für das große Cockpit (ab 1.2.0).

- Papierkorb im Vault: Jede Sammelaktion legt vorher eine Kopie der betroffenen Dateien und ein lesbares
  Protokoll ab. Nichts wird gelöscht, alles lässt sich mit einem Klick zurücknehmen.
- Sammelaktionen auf dem Board (abhaken, ins Archiv, verschieben), zeilengenau und mit Handarbeit-Prüfung.
- Vorbereitungsblöcke: liest Blocker aus dem Outlook-Kalender, ordnet sie großen Terminen zu und schlägt
  fehlende Vorbereitungszeit im Cockpit-Kalender vor (nicht in Outlook).
- Fokus-Satz je Tag und eigene Kalendereinträge des Cockpits (Vorschläge, angenommene Blöcke).
"""
import datetime as dt
import os
import hashlib
import json
import threading
import re
import shutil
import time
from pathlib import Path

import cockpit as c
import daten
import project_status

TRASH_DEFAULT = "08 Lokale Dateien/Sicherungen/Cockpit-Papierkorb"



def news_names(kunden):
    """Kürzel aus Quellen.md (z. B. „MI“) → Name der Organisation. Vorrang hat die Datenbank:
    Kürzel-Feld, Name oder weiterer Name einer Organisation. Sonst der Name aus Quellen.md."""
    out = {k["k"]: k.get("name") or k["k"] for k in kunden if k.get("k")}
    found = set()
    ix = c.LAST.get("ix") if getattr(c, "WORKPLACE", False) else None
    if not ix:
        return out, found
    try:
        orgs = ix.orgs()
        by_kurz = {}
        for o in orgs:
            for v in [o.get("kurz") or ""]:
                for part in re.split(r"[,;/]", v):
                    if part.strip():
                        by_kurz.setdefault(part.strip().casefold(), o["name"])
        for k, name in list(out.items()):
            hit = by_kurz.get(k.casefold())
            if not hit:
                for cand in (name, k):
                    it = ix.find(cand, "organisation")
                    if it:
                        hit = it["name"]
                        break
            if not hit:   # „Musterstadt“ → „Stadt Musterstadt“: genau eine Organisation enthält den Namen als ganzes Wort
                rx = re.compile(r"(?<!\w)%s(?!\w)" % re.escape(name), re.I)
                L = [o["name"] for o in orgs if rx.search(o["name"]) or rx.search(o.get("alias") or "")]
                hit = L[0] if len(L) == 1 else None
            if hit:
                out[k] = hit
                found.add(k)
    except Exception:
        pass
    return out, found

def trash_rel(cfg):
    if c.WORKPLACE and not c.vault_layout():     # im bisherigen Vault bleibt der gewohnte Papierkorb
        return "System/Papierkorb"
    return ((cfg.get("paths") or {}).get("trash") or TRASH_DEFAULT).strip("/\\").replace("\\", "/")


# ======================================================================= Papierkorb
def _trash_dir(vault: Path, cfg, label):
    base = vault / trash_rel(cfg)
    base.mkdir(parents=True, exist_ok=True)
    name = time.strftime("%Y-%m-%d %H-%M-%S ") + re.sub(r'[\\/:*?"<>|]', "", label)[:40].strip()
    d, n = base / name, 2
    while True:
        try:
            d.mkdir()          # mkdir statt exists()+mkdir: zwei gleichzeitige Aktionen bekommen getrennte Ordner
            return d
        except FileExistsError:
            d = base / ("%s (%d)" % (name, n))
            n += 1


def file_hash(p: Path):
    try:
        return hashlib.sha1(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


KI_FILES = (".docx", ".pptx", ".txt")     # Dateien, die „Mit KI ändern“ bearbeitet (ab 2.0.62)


def _safe_file(vault: Path, rel: str):
    """Wie c.safe_path, erlaubt aber auch die Dateiarten, die die KI ändern darf."""
    if isinstance(rel, str) and rel.lower().endswith(KI_FILES):
        p = (vault / rel).resolve()
        if c.inside(vault, p):
            return p
        raise c.Conflict("Pfad nicht erlaubt")
    return c.safe_path(vault, rel)


def _keep_copy(vault: Path, folder: Path, rel: str, note=""):
    """Kopie einer Vault-Datei in den Papierkorb. Endung .txt, damit Obsidian die alten Aufgaben nicht doppelt zählt
    (Textdokumente und Präsentationen behalten ihre Endung, damit sie sich direkt öffnen lassen)."""
    src = _safe_file(vault, rel)
    # Kurzer Name: Windows erlaubt nur 260 Zeichen im ganzen Pfad. Der volle Vault-Pfad steht im Protokoll.
    nr = len(list(folder.glob("*.txt"))) + 1
    stem = re.sub(r'[\\/:*?"<>|]', "", Path(rel).stem)[:50].strip()
    ext = src.suffix.lower() if src.suffix.lower() in (".docx", ".pptx") else ".txt"
    nr += len(list(folder.glob("*.docx"))) + len(list(folder.glob("*.pptx")))
    dst = folder / ("%s%02d %s%s" % ("zurück " if note else "", nr, stem, ext))
    shutil.copy2(src, dst)
    return dst.name


def _read_lines(p: Path):
    b = p.read_bytes()
    bom = b.startswith(b"\xef\xbb\xbf")
    text = b[3:].decode("utf-8") if bom else b.decode("utf-8")
    return text.split("\n"), bom


def _find(lines, line_no, expected):
    strip = lambda s: s[:-1] if s.endswith("\r") else s
    idx = line_no - 1
    if 0 <= idx < len(lines) and strip(lines[idx]) == expected:
        return idx
    hits = [i for i, l in enumerate(lines) if strip(l) == expected]
    return hits[0] if len(hits) == 1 else None


def archive_marker(line, today):
    m = c.TASK_RE.match(line)
    if not m:
        raise c.Conflict("Keine Todo-Zeile")
    if re.search(r"(?<!\S)#archiv\b", m.group(4)):
        return line                      # schon im Archiv: nichts doppelt anhängen
    content = re.sub(r"\s*⏳\s*\d{4}-\d{2}-\d{2}", "", m.group(4)).rstrip()
    return m.group(1) + m.group(2) + m.group(3) + content + " #archiv"


LABELS = {"done": "Abgehakt", "archiv": "Ins Archiv gelegt", "today": "Auf heute gelegt", "tomorrow": "Auf morgen gelegt",
          "week": "In diese Woche gelegt", "next": "In nächste Woche gelegt", "later": "Auf später gelegt",
          "hold": "Auf Warten gesetzt", "inbox": "Datum entfernt", "cancel": "Gestrichen"}


def bulk(vault: Path, cfg, target, items, today):
    """Ändert viele Todo-Zeilen auf einmal. Prüft jede Zeile (Handarbeit-Regel), sichert vorher jede Datei."""
    if target not in LABELS:
        raise c.Conflict("Unbekanntes Ziel")
    if not items:
        raise c.Conflict("Keine Aufgaben ausgewählt")
    fn = (lambda l: archive_marker(l, today)) if target == "archiv" else (lambda l: c.set_marker(l, target, today))
    by_file = {}
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("raw"), str):
            raise c.Conflict("Ungültige Auswahl")
        by_file.setdefault(it.get("path"), []).append(it)
    for rel in by_file:          # alle Pfade vorher prüfen: nichts anfangen, wenn einer außerhalb des Vaults liegt
        c.safe_path(vault, rel)
    folder = _trash_dir(vault, cfg, "%s (%d %s)" % (LABELS[target], len(items), "Aufgabe" if len(items) == 1 else "Aufgaben"))
    changes, skipped, copies = [], [], []
    err = None
    with c._write_lock:
      try:
        for rel, its in by_file.items():
              p = c.safe_path(vault, rel)
              lines, bom = _read_lines(p)
              todo = []
              for it in its:
                  idx = _find(lines, int(it.get("line") or 0), it["raw"])
                  if idx is None:
                      skipped.append({"path": rel, "raw": it["raw"], "why": "inzwischen in Obsidian geändert"})
                      continue
                  old = lines[idx][:-1] if lines[idx].endswith("\r") else lines[idx]
                  try:
                      new = fn(old)
                  except c.Conflict as ex:
                      skipped.append({"path": rel, "raw": it["raw"], "why": str(ex)})
                      continue
                  if new != old:
                      todo.append((idx, old, new))
              if not todo:
                  continue
              copies.append({"file": _keep_copy(vault, folder, rel), "path": rel})
              for idx, old, new in todo:
                  cr = "\r" if lines[idx].endswith("\r") else ""
                  lines[idx] = new + cr
                  changes.append({"path": rel, "line": idx + 1, "old": old, "new": new})
              c.write_text(p, "\n".join(lines), bom)
              # Protokoll nach jeder Datei fortschreiben: Bricht die App mittendrin ab, bleibt Rückgängig möglich
              _write_record(folder, {"action": target, "label": LABELS[target], "when": dt.datetime.now().isoformat(timespec="seconds"),
                                     "changes": changes, "skipped": skipped, "copies": copies, "undone": None,
                                     "error": "unvollständig (läuft noch oder abgebrochen)"})
      except Exception as ex:   # mittendrin abgebrochen: das Protokoll muss trotzdem stimmen, damit Rückgängig geht
        err = ex
    if not changes and not copies and not err:
        try:
            folder.rmdir()      # nichts geändert: leeren Papierkorb-Ordner nicht stehen lassen (er ist leer)
        except OSError:
            pass
        return {"changed": 0, "skipped": skipped, "trash": None}
    _write_record(folder, {"action": target, "label": LABELS[target], "when": dt.datetime.now().isoformat(timespec="seconds"),
                           "changes": changes, "skipped": skipped, "copies": copies, "undone": None,
                           "error": str(err) if err else None})
    if err:
        raise c.Conflict("Abgebrochen nach %d Änderungen (%s). Protokoll und Rückgängig liegen im Papierkorb." % (len(changes), err))
    return {"changed": len(changes), "skipped": skipped, "trash": folder.name}


ID_SKIP = {".git", ".obsidian", ".trash", ".claude", ".agents", "node_modules", "Papierkorb", "Vorlagen", "Templates", "Sicherungen", "_Archiv"}


def ids_assign(vault: Path, cfg, apply=False, kanban_map=None, alloc=None):
    """Gibt jeder offenen Aufgabe ohne Kennung eine feste ID („🆔 t7k2m“ am Zeilenende).
    Probelauf (apply=False) ändert nichts. Mit apply: vorher Kopie jeder Datei in EINEN Papierkorb-Ordner, Rückgängig dort.
    Vorlagen, Papierkorb, Sicherungen und Code-Blöcke bleiben unberührt."""
    trash = (vault / trash_rel(cfg)).resolve()
    plan, n_tasks = [], 0
    for root, dirs, files in os.walk(vault):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ID_SKIP and (Path(root) / d).resolve() != trash)
        for fn in sorted(files):
            if not fn.endswith(".md"):
                continue
            p = Path(root) / fn
            rel = p.relative_to(vault).as_posix()
            if rel.startswith(("System/", c.PATHS["cockpit"] + "/")):     # Briefings, Zusagen, Kalender: von der App/Claude erzeugt
                continue
            try:
                lines, bom = _read_lines(p)
            except (OSError, UnicodeDecodeError):
                continue
            fence, hits = False, []
            for i, l in enumerate(lines):
                if l.strip().startswith(("```", "~~~")):
                    fence = not fence
                    continue
                if fence:
                    continue
                m = c.TASK_RE.match(l.rstrip("\r"))
                if m and m.group(2) == " " and not c.TID_RE.search(m.group(4)) and m.group(4).strip() \
                        and not (getattr(c, "ZUSAGE_RE", None) and c.ZUSAGE_RE.search(l)):
                    hits.append(i)
            if hits:
                plan.append((rel, p, hits))
                n_tasks += len(hits)
    res = {"files": len(plan), "tasks": n_tasks, "examples": [r for r, _, _ in plan[:12]], "applied": False}
    if not apply or not plan:
        return res
    _cache = {}

    def _txt(p, i):
        try:
            if p not in _cache:
                _cache[p] = _read_lines(p)[0]
            m = c.TASK_RE.match(_cache[p][i].rstrip("\r"))
            return c.clean_md(c.MARK_RE.sub("", m.group(4)))[:200] if m else ""
        except Exception:
            return ""
    ids = alloc([(rel, _txt(p, i)) for rel, p, hits in plan for i in hits]) if alloc else None
    folder = _trash_dir(vault, cfg, "Aufgaben-IDs (%d %s)" % (n_tasks, "Aufgabe" if n_tasks == 1 else "Aufgaben"))
    changes, copies, moved, used = [], [], {}, set()
    with c._write_lock:
        for rel, p, hits in plan:
            lines, bom = _read_lines(p)
            copies.append({"file": _keep_copy(vault, folder, rel), "path": rel})
            for i in hits:
                l = lines[i]
                cr = "\r" if l.endswith("\r") else ""
                old = l[:-1] if cr else l
                m = c.TASK_RE.match(old)
                if not m or m.group(2) != " " or c.TID_RE.search(m.group(4)):
                    continue
                tid = ids.pop(0) if ids else c.new_tid()
                while tid in used:
                    tid = c.new_tid()
                used.add(tid)
                new = old.rstrip() + " 🆔 " + tid
                lines[i] = new + cr
                changes.append({"path": rel, "line": i + 1, "old": old, "new": new})
                if kanban_map is not None:
                    k = rel + "|" + c.clean_md(c.MARK_RE.sub("", m.group(4)))
                    if k in kanban_map:
                        moved["id:" + tid] = kanban_map[k]
            c.write_text(p, "\n".join(lines), bom)
            _write_record(folder, {"action": "ids", "label": "Aufgaben-IDs vergeben", "when": dt.datetime.now().isoformat(timespec="seconds"),
                                   "changes": changes, "skipped": [], "copies": copies, "undone": None, "error": "unvollständig"})
    _write_record(folder, {"action": "ids", "label": "Aufgaben-IDs vergeben", "when": dt.datetime.now().isoformat(timespec="seconds"),
                           "changes": changes, "skipped": [], "copies": copies, "undone": None, "error": None})
    res.update(applied=True, changed=len(changes), trash=folder.name, kanban=moved)
    return res


def _write_record(folder: Path, rec):
    (folder / "undo.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["---", "typ: protokoll", "aktion: " + rec["label"], "datum: " + rec["when"][:16].replace("T", " "), "---", "",
          "# %s, %s" % (rec["label"], rec["when"][:16].replace("T", " ")), "",
          ("Workplace hat %d %s in den Papierkorb gelegt (hier im Ordner, Notizen mit Endung .md.txt). " % (len(rec["moved"]), "Eintrag" if len(rec["moved"]) == 1 else "Einträge") if rec.get("moved") else
           "Workplace hat %d Zeilen geändert. " % len(rec["changes"]) if not rec.get("restore") else
           "Workplace hat diese Datei geändert (%s). " % rec["label"]) +
          "Die Dateien vor der Änderung liegen hier als Kopie (Endung .txt). "
          "Zurücknehmen geht in Workplace unter Papierkorb.", ""]
    if rec.get("undone"):
        md += ["**Zurückgenommen am %s.**" % rec["undone"][:16].replace("T", " "), ""]
    for m in rec.get("moved") or []:
        md += ["- `%s` (vorher: %s)" % (m["to"], m["from"])]
    last = None
    for ch in rec["changes"]:
        if ch["path"] != last:
            md += ["## [[%s]]" % ch["path"][:-3], ""]
            last = ch["path"]
        md += ["```", "vorher:  " + ch["old"], "nachher: " + ch["new"], "```"]
    if rec["skipped"]:
        md += ["", "## Nicht geändert", ""] + ["- %s: %s" % (s["why"], s["raw"].strip()[:140]) for s in rec["skipped"]]
    cps = [x for x in rec.get("copies") or [] if isinstance(x, dict)]
    if cps:
        md += ["", "## Kopien in diesem Ordner", ""] + ["- `%s` = %s" % (x["file"], x["path"]) for x in cps]
    (folder / "Protokoll.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def trash_list(vault: Path, cfg, limit=30):
    base = vault / trash_rel(cfg)
    out = []
    if not base.is_dir():
        return out
    recs = []
    for d in (x for x in base.iterdir() if x.is_dir()):
        try:
            recs.append((d, json.loads((d / "undo.json").read_text(encoding="utf-8"))))
        except Exception:
            continue
    recs.sort(key=lambda x: (str(x[1].get("when") or ""), x[0].name), reverse=True)     # neueste zuerst, nach Zeit statt Ordnername
    for d, rec in recs[:limit]:
        mv = rec.get("moved") or []
        # Spiegel-Dateien ohne Datensatz räumt die App selbst weg; Zurücknehmen würde sie nur wieder hinlegen
        auto = bool(mv) and not rec["changes"] and all(str(m.get("why", "")).startswith("Kern-Datei ohne Datensatz") for m in mv)
        lab = ("Veraltete Spiegel-Datei weggeräumt (%s)" % ", ".join(Path(m["from"]).stem for m in mv[:2])) if auto else rec["label"]
        out.append({"id": d.name, "label": lab, "auto": auto, "when": rec["when"], "count": len(rec["changes"]) or len(rec.get("restore") or []) or len(rec.get("moved") or []),
                    "unit": "zeile" if rec["changes"] else "datei",
                    "skipped": len(rec["skipped"]), "undone": rec.get("undone"),
                    "files": sorted({ch["path"] for ch in rec["changes"]} | {r["path"] for r in rec.get("restore") or []} | {m["from"] for m in rec.get("moved") or []})[:6],
                    "sample": [ch["old"].strip()[:90] for ch in rec["changes"][:3]],
                    "path": trash_rel(cfg) + "/" + d.name + "/Protokoll.md"})
    return out


def trash_archive(vault: Path, cfg, days=90):
    """Ältere Papierkorb-Einträge in einen Archiv-Ordner daneben verschieben. Nichts wird gelöscht."""
    base = vault / trash_rel(cfg)
    arch = base.parent / "Papierkorb-Archiv"
    cut = (dt.datetime.now() - dt.timedelta(days=int(days))).isoformat(timespec="seconds")
    n = 0
    if base.is_dir():
        for d in sorted(x for x in base.iterdir() if x.is_dir()):
            try:
                when = json.loads((d / "undo.json").read_text(encoding="utf-8")).get("when") or ""
            except Exception:
                continue
            if when and when < cut:
                arch.mkdir(parents=True, exist_ok=True)
                tgt, k = arch / d.name, 2
                while tgt.exists():
                    tgt, k = arch / ("%s (%d)" % (d.name, k)), k + 1
                d.rename(tgt)
                n += 1
    return {"moved": n, "archiv": (trash_rel(cfg).rsplit("/", 1)[0] + "/Papierkorb-Archiv") if "/" in trash_rel(cfg) else "Papierkorb-Archiv"}


def trash_count(vault: Path, cfg):
    """Zahl der Papierkorb-Einträge, die noch nicht zurückgenommen sind (ohne Begrenzung)."""
    base = vault / trash_rel(cfg)
    n = 0
    if base.is_dir():
        for d in base.iterdir():
            f = d / "undo.json"
            if d.is_dir() and f.is_file():
                try:
                    if not json.loads(f.read_text(encoding="utf-8")).get("undone"):
                        n += 1
                except Exception:
                    pass
    return n


_undo_lock = threading.Lock()


def trash_undo(vault: Path, cfg, rid):
    with _undo_lock:      # Doppelklick: der zweite Aufruf sieht „Schon zurückgenommen“ statt eines falschen Konflikts
        return _trash_undo(vault, cfg, rid)


def _anker(z):
    """Vergleichsform einer Nachbarzeile: Haken, Datumszeichen, #hold und ID dürfen sich seitdem geändert haben."""
    z = re.sub(r"^(\s*(?:[-*+]|\d+[.)])\s+)\[.\]", r"\1[ ]", z.rstrip())
    return c.MARK_RE.sub("", z).rstrip()


def _nachbarn(L, von, bis):
    """Die nächste nicht leere Zeile vor und nach dem Bereich, dazu die Zahl der Leerzeilen davor."""
    v = next((i for i in range(von - 1, -1, -1) if L[i].strip()), None)
    n = next((i for i in range(bis, len(L)) if L[i].strip()), None)
    return (_anker(L[v]) if v is not None else None, _anker(L[n]) if n is not None else None, von - 1 - (v if v is not None else -1))


def block_von(alt, neu_):
    """Der geänderte Zeilenblock zwischen zwei Fassungen, mit den Nachbarzeilen als Anker."""
    a = 0
    while a < len(alt) and a < len(neu_) and alt[a] == neu_[a]:
        a += 1
    e = 0
    while e < len(alt) - a and e < len(neu_) - a and alt[len(alt) - 1 - e] == neu_[len(neu_) - 1 - e]:
        e += 1
    b = {"alt": alt[a:len(alt) - e], "neu": neu_[a:len(neu_) - e]}
    b["vor"], b["nach"], b["leer"] = _nachbarn(neu_, a, len(neu_) - e)
    n = len(b["neu"])
    b["mal"] = sum(neu_[i:i + n] == b["neu"] for i in range(len(neu_) - n + 1)) if n else 0
    return b


def _block_zurueck(vault: Path, d: Path, r):
    """Setzt nur den Block dieser Änderung zurück. False, wenn die Stelle nicht eindeutig ist: Dann lieber ablehnen
    als eine fremde Zeile umschreiben."""
    b = r["block"]
    p = _safe_file(vault, r["path"])
    roh, bom = _read_lines(p)
    crlf = any(l.endswith("\r") for l in roh)
    L = [l[:-1] if l.endswith("\r") else l for l in roh]
    n = len(b["neu"])
    if n and not any(x.strip() for x in b["neu"]):
        return False
    if n:
        hits = [i for i in range(len(L) - n + 1) if L[i:i + n] == b["neu"]]
        beide = [i for i in hits if _nachbarn(L, i, i + n)[:2] == (b["vor"], b["nach"])]
        if len(beide) == 1:
            i = beide[0]
        elif len(hits) == 1 and b.get("mal") == 1:      # die Zeile gab und gibt es nur einmal
            i = hits[0]
        else:
            return False
    else:               # gelöschte Zeilen: nur dorthin, wo beide Nachbarn noch aufeinander folgen
        fuge = {}
        for i in range(len(L) + 1):
            v, nn, leer = _nachbarn(L, i, i)
            if (v, nn) == (b["vor"], b["nach"]):
                fuge.setdefault(i - leer, []).append((abs(leer - b["leer"]), i))
        if len(fuge) == 1:
            i = min(next(iter(fuge.values())))[1]
        else:           # dazwischen ist etwas dazugekommen: hinter die Zeile davor, wenn beide Nachbarn genau einmal und in der alten Folge da sind
            A = [_anker(l) for l in L]
            v = -1 if b["vor"] is None else A.index(b["vor"]) if A.count(b["vor"]) == 1 else None
            nn = len(L) if b["nach"] is None else A.index(b["nach"]) if A.count(b["nach"]) == 1 else None
            if fuge or v is None or nn is None or v >= nn:
                return False
            i = v + 1
            while i < nn and i - v - 1 < b["leer"] and not L[i].strip():
                i += 1
            ein = lambda l: len(re.match(r"\s*", l.expandtabs(4)).group(0))
            erste = next((l for l in b["alt"] if l.strip()), "")
            if i < len(L) and L[i].strip() and ein(L[i]) > ein(erste):      # Unterpunkte der Zeile davor nicht an sich ziehen
                return False
    _keep_copy(vault, d, r["path"], "vor dem Zurücknehmen – ")
    c.write_text(p, ("\r\n" if crlf else "\n").join(L[:i] + b["alt"] + L[i + n:]), bom)
    return True


def _trash_undo(vault: Path, cfg, rid):
    if not isinstance(rid, str):
        raise c.Conflict("Eintrag nicht gefunden")
    d = vault / trash_rel(cfg) / rid
    if "/" in rid or "\\" in rid or rid.strip() in ("", ".", "..") or not (d / "undo.json").exists():   # „..“ mitten im Namen ist erlaubt
        raise c.Conflict("Eintrag nicht gefunden")
    rec = json.loads((d / "undo.json").read_text(encoding="utf-8"))
    if rec.get("undone"):
        raise c.Conflict("Schon zurückgenommen")
    by_file, back, skipped = {}, 0, []
    ablage = None
    if rec.get("ablage"):                # Datei aus der Inbox: erst sie zurücklegen, dann die Zeilen in den Notizen
        import einsortieren
        ablage = dict(rec["ablage"], name=einsortieren.zurueck(vault, rec), id=rid)
        back += 1
    if rec.get("moved"):                 # gelöschte Dateien und Ordner (Workplace) an ihre alte Stelle zurück
        import workplace
        workplace.undo_pruefen(vault, d, rec)
        with c._write_lock:
            b2, s2 = workplace.undo_moved(vault, d, rec)
        back += b2
        skipped += s2
        skipped += workplace.kern_after_undo(vault, cfg, rec)
    for r in rec.get("restore") or []:   # ganze Datei zurück (Quellen-Einstellungen)
        src = d / r["file"]
        if not src.exists():
            skipped.append(r["path"])
            continue
        with c._write_lock:
            dst = _safe_file(vault, r["path"])
            if not dst.exists() and (r.get("after") or not dst.parent.is_dir()):
                # verschoben, umbenannt oder gelöscht: Ein neues Exemplar am alten Ort wäre eine zweite Notiz mit derselben ID
                skipped.append("%s (liegt nicht mehr an dieser Stelle; die alte Fassung liegt als Kopie in diesem Papierkorb-Eintrag)" % r["path"])
                continue
            if dst.exists() and not r.get("after") and rec.get("action") == "ki-datei" and file_hash(dst) != file_hash(src):
                # Auftrag wurde unterbrochen (Neustart): unklar, was von der KI stammt und was danach von Hand kam
                skipped.append("%s (der KI-Auftrag wurde unterbrochen, spätere Änderungen lassen sich nicht unterscheiden; die alte Fassung liegt als Kopie in diesem Papierkorb-Eintrag)" % r["path"])
                continue
            if dst.exists() and r.get("block") and file_hash(dst) != r.get("after"):
                # Andere Stellen der Notiz haben sich geändert: nur die betroffenen Zeilen zurücksetzen
                if _block_zurueck(vault, d, r):
                    back += 1
                    continue
            if dst.exists() and r.get("after") and file_hash(dst) != r["after"]:
                # Datei wurde seitdem geändert (von Hand, durch Claude oder eine spätere Cockpit-Aktion):
                # nicht überschreiben, sonst gingen diese Änderungen verloren
                skipped.append("%s (%s, die alte Fassung liegt als Kopie in diesem Papierkorb-Eintrag)" % (
                    r["path"], "an dieser Stelle wurde seitdem weiter geändert; nimm zuerst die spätere Änderung zurück" if r.get("block") else "seitdem geändert"))
                continue
            if dst.exists():
                _keep_copy(vault, d, r["path"], "vor dem Zurücknehmen – ")
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".cockpit-tmp")
            tmp.write_bytes(src.read_bytes())
            c.safe_replace(tmp, dst)
            back += 1
    for ch in rec["changes"]:
        by_file.setdefault(ch["path"], []).append(ch)
    with c._write_lock:
        for rel, chs in by_file.items():
            p = c.safe_path(vault, rel)
            if not p.is_file():
                skipped.append("%s (liegt nicht mehr an dieser Stelle)" % rel)
                continue
            lines, bom = _read_lines(p)
            hit = []
            for ch in chs:
                idx = _find(lines, ch["line"], ch["new"])
                if idx is None:
                    skipped.append(ch["new"].strip()[:120])
                else:
                    hit.append((idx, ch))
            if not hit:
                continue
            _keep_copy(vault, d, rel, "vor dem Zurücknehmen – ")
            for idx, ch in hit:
                cr = "\r" if lines[idx].endswith("\r") else ""
                lines[idx] = ch["old"] + cr
                back += 1
            c.write_text(p, "\n".join(lines), bom)
    if back == 0 and skipped:
        raise c.Conflict("Nichts zurückgenommen: " + "; ".join(skipped)[:300])
    rec["undone"] = dt.datetime.now().isoformat(timespec="seconds")
    rec["undo_skipped"] = skipped
    _write_record(d, rec)
    return {"restored": back, "skipped": skipped} | ({"ablage": ablage} if ablage else {})


# ======================================================================= Vorbereitungsblöcke
BLOCKER = re.compile(r"vorbereit|blocker|arbeitsblock|fokuszeit|erstellen|überarbeiten|ausarbeit|konzept(?:arbeit)?\b|\bvb\b", re.I)
BIG = re.compile(r"workshop|vortrag|keynote|impuls|präsentation|praesentation|abgabe|deadline|einreich|klausur|strategie|"
                 r"lenkungs|steuerungs|ausschuss|konferenz|kongress|fachtag|messe|moderation|abschluss", re.I)
DUE = re.compile(r"abgabe|deadline|einreich|frist", re.I)
STOP = set("und oder der die das den dem des mit für von zum zur bei auf aus nach vor über ein eine einen termin "
           "vorbereitung blocker workshop meeting call teams online stadt kreis landkreis".split())


def _words(t):
    return {w for w in re.findall(r"[a-zäöüß0-9]{4,}", (t or "").lower()) if w not in STOP}


def _dur_h(e):
    return (dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"])).total_seconds() / 3600


def slots_als_termine(slots):
    """Eingeplante Zeiten in der Form von Kalendereinträgen, damit sie die freie Zeit mindern."""
    return [{"start": "%sT%s:00" % (s["date"], s["start"]), "end": "%sT%s:00" % (s["date"], s["end"]), "title": s.get("title") or "", "allday": False,
             "busy": "BUSY", "follow": False, "meeting": False, "recurring": False} for s in slots if s.get("status") == "eingeplant"]


def _free_gaps(events, day, cfg, now):
    s_h, e_h = cfg.get("workday_start", 8), cfg.get("workday_end", 18)
    ws, we = dt.datetime.combine(day, dt.time(s_h)), dt.datetime.combine(day, dt.time(e_h))
    if day == now.date():
        ws = max(ws, (now + dt.timedelta(minutes=30)).replace(minute=0 if now.minute < 30 else 30, second=0, microsecond=0))
    busy = []
    for e in events:
        if e["start"][:10] != day.isoformat() or e.get("follow"):
            continue
        if e.get("allday"):
            if e.get("busy") == "OOF" or re.search(r"urlaub|krank|dienstreise|kongress|messe", e["title"], re.I):
                return []
            continue
        if e.get("busy") == "FREE":
            continue
        busy.append((dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"])))
    lb = c.lunch_block(day, cfg)
    if lb:
        busy.append(lb)
    busy.sort()
    gaps, cur = [], ws
    for a, b in busy:
        if a > cur:
            gaps.append((cur, min(a, we)))
        cur = max(cur, b)
    if cur < we:
        gaps.append((cur, we))
    return [(a, b) for a, b in gaps if (b - a) >= dt.timedelta(minutes=60)]


ESC = {"h": 2, "m": 1, "l": -2}


def prepplan(events, today, cfg, slots, horizon=21):
    energy = {str(k): v for k, v in (((cfg.get("app") or {}).get("energy")) or {}).items()}
    """Große Termine der nächsten drei Wochen mit ihren Vorbereitungsblöcken; wo Zeit fehlt, Vorschläge für freie Lücken."""
    now = dt.datetime.now()
    until = (today + dt.timedelta(days=horizon)).isoformat()
    evs = [e for e in events if today.isoformat() <= e["start"][:10] <= until and not e.get("follow")]
    blockers = [e for e in evs if not e.get("allday") and BLOCKER.search(e["title"]) and not e.get("talk")]
    targets = []
    for e in evs:
        if not e.get("allday") and dt.datetime.fromisoformat(e["start"]) <= now:
            continue
        if BLOCKER.search(e["title"]) and not e.get("talk"):
            continue
        if e.get("optional") or re.search(r"privat|urlaub|geburtstag", e["title"], re.I):
            continue
        if e.get("allday"):
            if DUE.search(e["title"]):
                targets.append(e)
            continue
        if e.get("talk") or (BIG.search(e["title"]) and (e.get("meeting") or _dur_h(e) >= 2 or DUE.search(e["title"]))):
            targets.append(e)
    belegt = events + slots_als_termine(slots)
    used_gaps = []
    out = []
    taken = {(s["date"], s["start"]) for s in slots if s.get("status") != "verworfen"}
    for t in sorted(targets, key=lambda x: x["start"]):
        tw = _words(t["title"]) | _words(t.get("project"))
        tstart = dt.datetime.fromisoformat(t["start"])
        linked = []
        for b in blockers:
            bs = dt.datetime.fromisoformat(b["start"])
            if not (tstart - dt.timedelta(days=horizon) <= bs < tstart):
                continue
            same = (t.get("project") and b.get("project") == t.get("project")) or (tw & _words(b["title"]))
            if same:
                linked.append(b)
        key = t["start"][:16] + "|" + t["title"]
        own = [s for s in slots if s.get("for_key") == key and s.get("status") == "eingeplant"]
        have = sum(_dur_h(b) for b in linked) + sum(
            (dt.datetime.fromisoformat(s["date"] + "T" + s["end"]) - dt.datetime.fromisoformat(s["date"] + "T" + s["start"])).total_seconds() / 3600
            for s in own)
        need = 4.0 if DUE.search(t["title"]) else 3.0 if (t.get("talk") or re.search(r"workshop|vortrag|keynote|moderation", t["title"], re.I)) else 2.0
        miss = max(0.0, need - have)
        sugg = []
        if miss >= 0.5:
            d = tstart.date()       # auch die freie Zeit am Termintag, bis zum Beginn
            rest = miss
            while d >= today and rest > 0 and len(sugg) < 3:
                if d.weekday() < 5 and not c.feiertag(d):
                    # Kandidaten im freien Zeitfenster; mit Energiekurve gewinnt die energiereichste Stunde
                    cands = []
                    for a, b in _free_gaps(belegt, d, cfg, now):
                        b = min(b, tstart)
                        a2 = a
                        for ua, ub in used_gaps:
                            if ua <= a2 < ub:
                                a2 = ub
                        ln = min((b - a2).total_seconds() / 3600, 2.0, max(rest, 1.0))
                        if ln < 1.0:
                            continue
                        starts = [a2]
                        if energy:
                            h = a2.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
                            while h + dt.timedelta(hours=ln) <= b:
                                starts.append(h)
                                h += dt.timedelta(hours=1)
                        for st_ in starts:
                            if (d.isoformat(), st_.strftime("%H:%M")) in taken:
                                continue
                            sc = sum(ESC.get(energy.get(str((st_ + dt.timedelta(minutes=30 * k)).hour), ""), 0) for k in range(int(ln * 2)))
                            cands.append((-sc, st_, ln))
                    if cands:
                        _, a2, ln = min(cands, key=lambda x: (x[0], x[1])) if energy else cands[0]
                        end = a2 + dt.timedelta(hours=ln)
                        sugg.append({"date": d.isoformat(), "start": a2.strftime("%H:%M"), "end": end.strftime("%H:%M"),
                                     "for_key": key, "title": "Vorbereitung: " + t["title"][:60],
                                     "energy": energy.get(str(a2.hour), "")})
                        used_gaps.append((a2, end))
                        rest -= ln
                d -= dt.timedelta(days=1)
        out.append({"key": key, "title": t["title"], "start": t["start"], "allday": bool(t.get("allday")),
                    "project": t.get("project"), "talk": bool(t.get("talk")), "due": bool(DUE.search(t["title"])),
                    "blockers": [{"start": b["start"], "end": b["end"], "title": b["title"]} for b in linked],
                    "own": own, "have_h": round(have, 1), "need_h": need,
                    "status": "ok" if miss < 0.5 else ("knapp" if have > 0 else "fehlt"),
                    "suggest": sorted(sugg, key=lambda s: (s["date"], s["start"]))})
    return out


def todo_in_project(t, p):
    """Gehört die Aufgabe zu diesem Projekt? Bei Projektordnern über den Pfad, damit gleich benannte
    Projekte verschiedener Kunden (z. B. zweimal „Website“) nicht vermischt werden."""
    if p.get("is_dir") and p.get("dir"):
        return (t.get("path") or "").startswith(p["dir"].rstrip("/") + "/")
    return t.get("project") == p["name"] and (t.get("path") or "") == p.get("path")


def kunde_of(t, projects):
    hit = next((p for p in projects if todo_in_project(t, p)), None)
    if hit:
        return hit.get("kunde")
    names = [p for p in projects if p["name"] == t.get("project")]
    return names[0].get("kunde") if len(names) == 1 else None


# ======================================================================= Zusatzdaten für das große Cockpit
# ---------------------------------------------------------------- Inbox: Ergebnis vom Aufräumen (ab 2.0.90)
AUFR_PROMPT = """

## Rückmeldung für die Inbox-Seite
work/place zeigt {{WEM}} das Ergebnis direkt auf der Inbox-Seite. Schreib deshalb ganz am Ende deiner Antwort je Sache genau eine Zeile, ohne Aufzählungszeichen und ohne Codeblock:
ABGELEGT | <Name der Datei, des Ordners oder kurzer Titel des Eintrags> | <Pfad der Zieldatei oder des Zielordners im Vault, mit Dateiendung>
OFFEN | <Name> | <ein Satz, warum es liegen bleibt>
Nenne nur, was du wirklich getan hast. Gab es nichts zu tun, schreib keine dieser Zeilen."""
AUFR_NUR_BD = """

## Nur der Brain Dump
Der Ordner Inbox Upload gehört nicht zu diesem Auftrag, auch wenn oben oder in einer CLAUDE.md etwas anderes steht: Dateien darin weder lesen noch verschieben, und die Datei „Eingang offen.md“ nicht schreiben. work/place liest und sortiert die Dateien in einem eigenen Schritt."""
_AUFR_ZEILE = re.compile(r"^[\s>*`-]*(ABGELEGT|OFFEN)\s*\|\s*(.+?)\s*\|\s*(.*?)[\s`]*$")
_AUFR_PROT = re.compile(r"(?:^|(?<=\S))- (\d{4}-\d\d-\d\d) (\d\d:\d\d) · (.*?)(?=- \d{4}-\d\d-\d\d \d\d:\d\d · |$)")
_AUFR_ARTEN = ("Eingang", "Sprachnotizen", "Inbox Upload", "Brain Dump per Durchgang")


def aufr_antwort(text):
    """Antwort der KI in (Kurztext, abgelegt, offen) zerlegen. Ohne die vereinbarten Zeilen bleibt nur der Kurztext."""
    ab, of, rest = [], [], []
    for l in str(text or "").splitlines():
        m = _AUFR_ZEILE.match(l)
        if m:
            x = {"name": m.group(2).strip("`[]* ")[:200], "text": m.group(3).strip("`[] ")[:300]}
            (ab if m.group(1) == "ABGELEGT" else of).append(x)
        elif not l.strip().startswith("```"):
            rest.append(l)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(rest)).strip()[:1500], ab[:80], of[:80]


def aufr_ergebnis(vault: Path, name, text, vor, nach, ok=True, fehler=""):
    """Ergebnis eines Laufs für die Inbox-Seite. vor/nach: Einträge im Inbox Upload vor und nach dem Lauf.
    Was die KI meldet, wird mit den Ordnern verglichen: Ziele, die es nicht gibt, bekommen keinen Link, und verschwundene
    Dateien ohne Meldung werden genannt."""
    kurz, ab, of = aufr_antwort(text)
    root = vault.resolve()
    da, abgelegt = set(nach), []
    for x in ab:
        if name == "eingang" and x["name"].rstrip("/") in da:       # gemeldet, liegt aber noch da
            of.append({"name": x["name"], "text": "Als abgelegt gemeldet, liegt aber noch im Inbox Upload."})
            continue
        rel = x["text"].split("|")[0].split("#")[0].strip().strip("/").replace("\\", "/")
        gibt = ""
        for r in ((rel, rel + ".md") if rel else ()):
            try:
                p = (vault / r).resolve()
                if c.inside(root, p) and p.exists():
                    gibt = r
                    break
            except (OSError, ValueError):
                pass
        abgelegt.append({"name": x["name"], "ziel": gibt or rel, "da": bool(gibt), "datei": bool(gibt) and (vault / gibt).is_file()})
    genannt = {x["name"].rstrip("/") for x in ab}
    for n in vor:
        if name == "eingang" and n not in da and n not in genannt:
            abgelegt.append({"name": n, "ziel": "", "da": False, "datei": False})
    gesehen, offen = set(), []
    for x in of:
        if x["name"] not in gesehen:
            gesehen.add(x["name"])
            offen.append({"name": x["name"], "grund": x["text"]})
    return {"art": name, "ok": bool(ok), "fehler": str(fehler or "")[:300], "text": kurz, "abgelegt": abgelegt, "offen": offen,
            "liegt": len(da)}


def aufr_protokoll(vault: Path, n=12):
    """Die letzten Zeilen zum Aufräumen aus dem Protokoll der KI-Läufe, das Neueste zuerst."""
    rel = c.PATHS["cockpit"] + "/Briefings/Protokoll Routinen.md"
    out = []
    for l in c.read(vault / rel).splitlines()[-600:]:
        for m in _AUFR_PROT.finditer(l):      # auch zwei Einträge in einer Zeile (fehlender Umbruch)
            art, _, rest = m.group(3).partition(":")
            if art.strip() in _AUFR_ARTEN:
                out.append({"at": m.group(1) + "T" + m.group(2), "art": art.strip(), "text": rest.strip()[:400]})
    return sorted(out, key=lambda x: x["at"], reverse=True)[:n], rel


def aufr_stand(vault: Path, st):
    """Für die Inbox-Seite: die letzten Läufe mit Einzelheiten, dazu ältere Zeilen aus dem Protokoll."""
    laeufe = [x for x in st.get("inbox_log") or [] if isinstance(x, dict)][:10]
    frueher, rel = aufr_protokoll(vault)
    art = {"eingang": "Eingang", "sprachnotizen": "Sprachnotizen", "dateien": "Inbox Upload", "hand": "Inbox Upload"}

    def schon(z):       # Zeile gehört zu einem Lauf, der oben mit Einzelheiten steht
        return any(art.get(x.get("art")) == z["art"] and str(x.get("von") or "")[:16] <= z["at"] <= str(x.get("at") or "")[:16] for x in laeufe)
    return {"laeufe": laeufe, "frueher": [z for z in frueher if not schon(z)], "protokoll": rel}


def inbox_vorschlaege(vault: Path, st):
    """Vorschläge zu Dateien im Inbox Upload, nur solange die Sache unverändert dort liegt: {Name: Vorschlag}."""
    import einsortieren
    up = vault / c.PATHS["inbox"] / "Inbox Upload"
    out = {}
    for k, v in (st.get("inbox_vorschlag") or {}).items():
        if isinstance(v, dict) and ".." not in k.split("/") and v.get("stand") and einsortieren.stand(up / k) == v["stand"]:
            out[k] = {x: y for x, y in v.items() if x != "stand"}
    return out


def inbox_teil(vault: Path, inbox, st):
    """Alles, was die Inbox-Seite zeigt. Liste und Zähler kommen aus dem Ordner, Vorschläge nur zu dem, was wirklich dort liegt."""
    return {"voice": inbox.get("voice_pending", ""), "voice_path": inbox.get("voice_path"),
            "braindump": inbox.get("braindump", []), "braindump_path": inbox.get("braindump_path"),
            "upload": inbox.get("upload", []), "upload_top": inbox.get("upload_top", []), "upload_files": inbox.get("upload_files", 0), "upload_all": inbox.get("upload_all", []),
            "vorschlag": inbox_vorschlaege(vault, st), "upload_dir": c.PATHS["inbox"] + "/Inbox Upload",
            "ergebnis": aufr_stand(vault, st)}


def focus_set(st, day, text, ref=""):
    """Eigener Fokus für einen Tag. ref verweist auf einen Termin oder eine Aufgabe, leer heißt freier Text."""
    st.setdefault("focus", {})[day] = text
    refs = st.setdefault("focus_ref", {})
    refs.pop(day, None)
    if text and ref:
        refs[day] = ref
        if (st.get("focus_off") or {}).get(ref, {}).get("mark") == "skip":
            del st["focus_off"][ref]


def focus_mark(st, key, mark, today):
    """Eintrag im Fokus abhaken (done, bleibt) oder für heute auslassen (skip). Alte Einträge fallen nach 60 Tagen weg."""
    limit = (today - dt.timedelta(days=60)).isoformat()
    marks = {k: v for k, v in (st.get("focus_off") or {}).items() if k != key and v.get("date", "") >= limit}
    if mark:
        marks[key] = {"mark": mark, "date": today.isoformat()}
    st["focus_off"] = marks


def focus_off(st, today):
    return {k: v["mark"] for k, v in (st.get("focus_off") or {}).items() if v["mark"] == "done" or v["date"] == today.isoformat()}


def focus_done_prep(plan, st):
    """Von Hand abgehakte Vorbereitungen gelten überall als fertig und bekommen keine Zeitvorschläge mehr."""
    marks = st.get("focus_off") or {}
    for p in plan:
        if marks.get("meet|" + p["key"], {}).get("mark") == "done":
            p.update(status="ok", suggest=[])
    return plan


def extra(d, data, cfg, today, st, vault: Path):
    todos = d["todos"]
    tf = lambda t: {k: t.get(k) for k in ("id", "tid", "text", "path", "line", "raw", "project", "col", "sched", "due", "hint", "source")} | \
        {"kunde": kunde_of(t, d["projects"]) or ("Daily Notes" if t["project"].startswith("Daily") else "Sonstige")}
    slots = st.get("slots", [])
    pipe = []
    for p in d["projects"]:
        st_ = (p.get("status") or "").lower()
        if p["group"] in ("done", "paused") or st_ == "pausiert":     # pausierte Projekte gehören nicht zu den Ideen
            continue
        tl = [t.lower() for t in p.get("tags") or []]
        phase = PHASE(st_)
        kind = "angebot" if ("angebot" in tl or "akquise" in tl or phase in (1, 2, 3)) else \
            "idee" if ("idee" in tl or phase == 0 or p["group"] == "paused") else None
        if kind:
            ptodos = [t for t in todos if todo_in_project(t, p)]
            ptodos.sort(key=lambda t: (t["col"] not in ("today", "week"), t.get("sched") or t.get("due") or "9999", t["line"]))
            pipe.append({"kind": kind, "name": p["name"], "kunde": p.get("kunde"), "status": p.get("status"),
                         "phase": phase if phase is not None else (2 if kind == "angebot" else 0),
                         "path": p["path"], "mtime": p.get("mtime"), "open": len(ptodos), "last_talk": p.get("last_talk"),
                         "todos": [tf(t) for t in ptodos[:6]]})
    for s in d["speaking"].get("planned", []):
        pipe.append({"kind": "vortrag", "name": s["title"], "kunde": s.get("ort"), "status": s["date"], "path": None, "mtime": None, "open": 0})
    ev_items = [i for i in d["veranstaltungen"]["items"] if not i["past"]]
    ev_items.sort(key=lambda i: i["von"])
    nf = lambda n: {k: n.get(k) for k in ("id", "title", "source", "via", "date", "kunden", "themen", "link", "level", "nds", "summary")}
    inbox = d["inbox"]
    nn = news_names(d["news"].get("kunden") or [])
    return {
        "boardT": [tf(t) for t in todos if not re.search(r"(?<!\S)#zusage\b", (t.get("raw") or "") + " " + (t.get("text") or ""))],   # Zusagen stehen im Schreibtisch, nicht als Karten
        "aeltere": d.get("aeltere") or 0, "daily_tage": d.get("daily_tage") or 21,
        "prepplan": focus_done_prep(prepplan(d["events"], today, cfg, slots), st),
        "slots": [s for s in slots if s.get("status") != "verworfen" and s["date"] >= today.isoformat()],
        "focus": (st.get("focus") or {}).get(today.isoformat()),
        "focus_ref": (st.get("focus_ref") or {}).get(today.isoformat(), ""),
        "focus_off": focus_off(st, today),
        "last_run": st.get("last_run") or {},
        "pipeline": pipe,
        "evAll": [{k: i.get(k) for k in ("src", "line", "raw", "von", "bis", "title", "ort", "status", "open", "art", "format", "veranstalter",
                                          "bezug", "notiz", "link", "zeit", "nds", "desc")} | {"themes": i.get("themes") or i.get("cats") or []}
                  for i in ev_items][:300],
        "newsAll": [nf(n) for n in d["news"]["items"]][:300],
        "newsSrc": [x for x in (d["news"].get("sources") or []) if not x.get("bg")],
        "newsRegion": d["news"].get("region", ""),
        "newsNames": nn[0],   # Kürzel → voller Kundenname (Filter, Radar)
        "newsOrgs": sorted(nn[0][k] for k in nn[1]),   # Namen, die es als Organisation in den Kontakten gibt
        "evFeeds": (d.get("veranstaltungen") or {}).get("feeds") or [],
        "evRegion": (d.get("veranstaltungen") or {}).get("region", ""),
        "eingang": inbox_teil(vault, inbox, st),
        "trash": trash_list(vault, cfg, 60),
        "trash_n": trash_count(vault, cfg),
        "trash_dir": trash_rel(cfg),
        "workday": [cfg.get("workday_start", 8), cfg.get("workday_end", 18)],
        "heat52": heat52(today, data.get("heat") or {}),
        "dailyAll": daily_all(today),
    }


def PHASE(st):
    """Phase der Pipeline aus dem status-Feld der Projektnotiz: Idee, Gespräch, Angebot, Beauftragt.
    Reihenfolge der Prüfung von „weit“ nach „früh“, damit z. B. „Angebotsentwurf“ Angebot ist."""
    s = project_status.read(st)[0]
    if s:
        return min(project_status.STATES.index(s), 3)      # ab „Beauftragt“ läuft das Projekt
    if re.search(r"abgelehnt|verloren|abgesagt|eingestellt", st):
        return None
    if re.search(r"beauftragt|gewonnen", st) or (re.search(r"zusage", st) and not re.search(r"ausstehend|offen|erwartet", st)):
        return 3
    if re.search(r"angebot|akquise|verhandl|zusage", st):
        return 2
    if re.search(r"gespräch|gespraech|anfrage|kontakt|sondier", st):
        return 1
    if re.search(r"idee|entwurf", st):
        return 0
    return None


def daily_all(today, days_back=400):
    """Alle Daily Notes der letzten gut zwölf Monate, schlank: Überschriften, erster Satz, Personen, Tags, offene Aufgaben."""
    hide = c.LAST.get("hide_tags", set())
    cut = (today - dt.timedelta(days=days_back)).isoformat()
    out = []
    for x in c.LAST.get("days", []):
        if x["date"] < cut:
            continue
        body = x.get("_body") or ""
        heads, lead = [], ""
        for l in body.splitlines():
            t = l.strip()
            if t.startswith("## "):
                h = c.clean_md(t[3:]).strip()
                if h and len(heads) < 20:
                    heads.append(h[:80])
            elif t and not lead and not t.startswith(("#", "---", "|", "<!--", "- [", ">")):
                lead = c.clean_md(re.sub(r"^[-*]\s+", "", t))[:180]
        out.append({"date": x["date"], "title": x.get("title") or x["date"], "path": x["path"],
                    "kontakte": (x.get("kontakte") or [])[:8],
                    "tags": [t for t in (x.get("tags") or []) if t.lower() not in hide][:6],
                    "todos": len(x.get("todos") or []), "heads": heads, "lead": lead, "size": len(body)})
    out.sort(key=lambda y: y["date"], reverse=True)
    return out


def heat52(today, heat):
    """Themen der letzten 52 Wochen aus den Daily Notes (für Monat bis Jahr), Ausblick aus der Wärmekarte."""
    days = c.LAST.get("days", [])
    hide = c.LAST.get("hide_tags", set())
    wk = lambda d: tuple(d.isocalendar()[:2])
    back = [wk(today - dt.timedelta(weeks=i)) for i in range(51, -1, -1)]
    bi = {w: i for i, w in enumerate(back)}
    B, N, BN = {}, {}, {}
    for x in days:
        try:
            w = wk(dt.date.fromisoformat(x["date"]))
        except Exception:
            continue
        if w not in bi:
            continue
        for t in x.get("tags") or []:
            tl = t.lower()
            if tl in hide or tl == "daily":
                continue
            B.setdefault(tl, [0] * 52)[bi[w]] += 1
            N.setdefault(tl, []).append(x["date"])
            BN.setdefault(tl, {}).setdefault(bi[w], []).append({"d": x["date"], "p": x.get("path", ""), "t": (x.get("title") or "")[:90]})
    ahead = {r["tag"]: r["a"] for r in heat.get("rows", [])}
    ahead_ev = {r["tag"]: r.get("ae") or [] for r in heat.get("rows", [])}
    tags = sorted(set(B) | set(ahead), key=lambda t: -(sum(B.get(t, [0] * 52)[-13:]) * 2 + sum(B.get(t, [0] * 52)) + sum(ahead.get(t, [0]) * 2)))[:24]
    return {"back": ["%d/%02d" % (w[0] % 100, w[1]) for w in back], "ahead": heat.get("ahead", []),
            "rows": [{"tag": t, "b": B.get(t, [0] * 52), "a": ahead.get(t, [0] * len(heat.get("ahead", []))),
                      "notes": sorted(set(N.get(t, [])))[-6:],
                      "bn": {str(k): v[:12] for k, v in BN.get(t, {}).items()}, "ae": ahead_ev.get(t, [])} for t in tags]}


# ======================================================================= Kundenseite
ABSPR = re.compile(r"vereinbart|abgesprochen|abgestimmt|zugesagt|zusage|absprache|nächste[rn]? schritt|bis (mo|di|mi|do|fr|ende|zum|\d)|"
                   r"schickt|liefert|übernimmt|kümmert|meldet sich|wünscht|soll bis|🤝", re.I)
PROMISE = re.compile(r"nächste[rn]? schritt|schickt|liefert|übernimmt|kümmert|meldet sich|wünscht|soll bis|bis (mo|di|mi|do|fr|ende|zum|\d)", re.I)
DECIDE = re.compile(r"vereinbart|abgestimmt|abgesprochen|entschied|entscheidung|beschlossen|festgelegt|tendenz|einig|absprache|🤝", re.I)


def _toks(t):
    return {w for w in re.findall(r"[a-zäöüß0-9]{4,}", t.lower())}


def _dupe(t, others):
    a = _toks(t)
    if not a:
        return False
    for b in others:
        if not b:
            continue
        sh = a & b
        r = len(sh) / max(1, min(len(a), len(b)))
        if r >= 0.6 or (r >= 0.5 and any(len(w) >= 8 for w in sh)):
            return True
    return False


MARK = re.compile(r"🤝|^\**absprache\**\s*:", re.I)


# Allgemeine Wörter in Organisationsnamen: allein kein Hinweis auf diese Organisation (sonst trifft „Kunde“ oder „Niedersachsen“ fast jede Notiz)
_KNAME_STOP = {"stadt", "region", "landkreis", "kreis", "gemeinde", "verwaltung", "kunde", "kunden", "projekt", "projekte", "test", "beispiel",
               "ministerium", "landesamt", "verband", "verbände", "kommunale", "kommunal", "gesellschaft", "stiftung", "zweckverband", "stadtwerke",
               "landeshauptstadt", "agentur", "institut", "deutschland", "bundesland", "landes", "digitales", "digitale", "innovation",
               "niedersachsen", "bayern", "berlin", "brandenburg", "bremen", "hamburg", "hessen", "sachsen", "thüringen", "saarland",
               "schleswig", "holstein", "mecklenburg", "vorpommern", "westfalen", "nordrhein", "rheinland", "pfalz", "württemberg", "baden", "anhalt"}


def _kname_keys(name, inst):
    base = re.sub(r"\s*\(.*?\)", "", name).strip()
    keys = {base, name}
    for w in re.split(r"[\s/,-]+", base):
        if len(w) >= 5 and w[0].isupper() and w.lower() not in _KNAME_STOP:
            keys.add(w)
    keys |= {i for i in inst if len(i) >= 3}
    return [k for k in keys if k]


def _sections(body):
    """Teilt eine Notiz an den ##-Überschriften."""
    out, head, lines = [], "", []
    for l in body.splitlines():
        if l.startswith("## "):
            if head or lines:
                out.append((head, lines))
            head, lines = c.clean_md(l[3:]).strip(), []
        elif not l.startswith("# "):
            lines.append(l)
    if head or lines:
        out.append((head, lines))
    return out


def _de_iso(s):
    """„12.12.“ oder „12.12.2026“ → ISO-Datum (Jahr fehlt: dieses Jahr)."""
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", s or "")
    if not m:
        return ""
    y = int(m.group(3)) if m.group(3) else dt.date.today().year
    y = y + 2000 if y < 100 else y
    return "%04d-%02d-%02d" % (y, int(m.group(2)), int(m.group(1)))


ART_NAMES = {"kunde": "Kunde", "interessent": "Interessent", "partner": "Partner", "netzwerk": "Netzwerk", "kontakt": "Kontakt",
             "intern": "Eigene Organisation"}


def kunden_details(kunden, d, cfg):
    """Mehr Inhalt je Kunde: Projekte mit Stand, Ansprechpartner, Notizen und Absprachen aus den Daily Notes,
    Gespräche, Themen. Nur lesen, nichts schreiben."""
    vault = Path(cfg["vault_path"])
    pby = {p["name"]: p for p in d["projects"]}
    try:
        insts = c.load_institutions(vault)
    except Exception:
        insts = {"inst": {}, "people": {}}
    me = {n.lower() for n in (cfg.get("self_names") or [])}
    days = c.LAST.get("days", [])
    hide = c.LAST.get("hide_tags", set())
    for k in kunden:
        P = [pby[n] for n in k["projects"] if n in pby]
        dirs = [p["dir"] for p in P]
        k["dirs"] = dirs
        k["proj"] = [{"name": p["name"], "path": p["path"], "status": p["status"], "group": p["group"], "todos": p.get("open", 0), "health": p.get("health"), "next_event": p.get("next_event"),
                      "done": p["done"], "talks": p["talks"], "last_talk": p["last_talk"], "mtime": p["mtime"],
                      "tags": p["tags"][:5], "slides": p["slides"][:2]} for p in P]
        keys = _kname_keys(k["name"], k.get("inst") or [])
        rx = re.compile(r"(?<![\wäöüß])(" + "|".join(re.escape(x) for x in sorted(keys, key=len, reverse=True)) + r")(?![\wäöüß])", re.I) if keys else None
        pnames = [p["name"] for p in P]
        klow = [x.lower() for x in keys] if keys else []
        notes, tags, ppl = [], {}, {}
        for x in sorted(days, key=lambda y: y["date"], reverse=True):
            body = x.get("_body") or ""
            if "_low" not in x:
                x["_low"] = body.lower()
            # Schnelltest per Teilstring vor dem teuren Ausdruck (jeder Schlüssel muss wörtlich vorkommen)
            kin = bool(rx) and any(kk in x["_low"] for kk in klow)
            linked = any(lp.startswith(tuple(dirs)) for lp in x.get("projects") or []) if dirs else False
            if not linked and not (kin and rx.search(body)) and not any(n in body for n in pnames):
                continue
            secs = []
            for head, lines in _sections(body):
                txt = head + "\n" + "\n".join(lines)
                if not (any(dd in txt for dd in dirs) or (kin and rx.search(txt)) or any(n in txt for n in pnames)):
                    continue
                pts, abs_, tds = [], [], []
                for l in lines:
                    t = l.strip()
                    if re.match(r"^[-*]\s+\[ \]", t):
                        tds.append(c.clean_md(re.sub(r"^[-*]\s+\[ \]\s+", "", t)).strip()[:160])
                        continue
                    if re.match(r"^[-*]\s+\[[xX]\]", t):
                        continue
                    if not t or t.startswith(("|", "<!--", "---", "```")):
                        continue
                    t2 = c.clean_md(re.sub(r"^([-*>]|\d+\.)\s+(\[.\]\s+)?", "", t)).strip()
                    if len(t2) < 3:
                        continue
                    if MARK.search(t2):
                        abs_.insert(0, re.sub(r"^\s*🤝\s*|^\**absprache\**\s*:\s*", "", t2, flags=re.I).replace("🤝", "").strip()[:220])
                    else:
                        (abs_ if ABSPR.search(t2) else pts).append(t2[:220])
                secs.append({"h": head[:90], "p": pts[:3], "a": abs_[:4], "t": tds[:3], "_x": txt})
            if not secs:
                continue
            for t in x.get("tags") or []:
                if t.lower() not in hide and t != "daily":
                    tags[t] = tags.get(t, 0) + 1
            st = " ".join(z.pop("_x") for z in secs)
            import workplace
            kont = workplace.section_people(x.get("kontakte") or [], st, me)
            for n in kont:
                q = ppl.setdefault(n, {"n": 0, "last": x["date"]}); q["n"] += 1
            notes.append({"date": x["date"], "path": x["path"], "title": x.get("title") or x["date"], "secs": secs[:3], "kontakte": kont[:6]})
            if len(notes) >= 10:
                break
        for p in P:
            for t in p["tags"]:
                tags[t] = tags.get(t, 0) + 2
        k["notes"] = notes
        k["tags"] = [t for t, _ in sorted(tags.items(), key=lambda z: -z[1])][:12]
        # Ansprechpartner: Institutionen.md, Projekt-Kontakte, Gespräche, Daily Notes
        for c2 in d.get("contacts") or []:
            if set(c2.get("solid_projects") or []) & set(pnames):
                q = ppl.setdefault(c2["name"], {"n": 0, "last": c2.get("last")}); q["n"] += c2.get("count", 1)
                if (c2.get("last") or "") > (q.get("last") or ""):
                    q["last"] = c2["last"]
        for name, pp in (insts.get("people") or {}).items():
            if pp.get("k") and pp["k"] in (k.get("inst") or []):
                ppl.setdefault(name, {"n": 0, "last": None})
        out = []
        for name, q in ppl.items():
            meta = (insts.get("people") or {}).get(name) or {}
            out.append({"name": name, "funktion": meta.get("funktion", ""), "inst": meta.get("k") or "",
                        "roles": [r["role"] for r in meta.get("roles", []) if r.get("role") and (not r.get("project") or r["project"] in pnames)][:2],
                        "n": q["n"], "last": q["last"]})
        out.sort(key=lambda z: (-(z["n"] or 0), z["name"]))
        # Ab 1.9.0 gilt die feste Zuordnung aus Institutionen.md samt „Nicht zuordnen“ (Workplace), nicht mehr
        # jeder Name, der irgendwo in einer Daily Note des Kunden steht
        try:
            import workplace
            wp = workplace.kunde_people(vault, k["name"], me)
            out = [{"name": q["name"], "funktion": q["funktion"], "inst": q["k"], "inst_name": q["inst"], "roles": q["roles"], "src": q["src"],
                    "project": q["project"], "n": (ppl.get(q["name"]) or {}).get("n", 0), "last": (ppl.get(q["name"]) or {}).get("last")} for q in wp["people"]]
            k["codes"] = wp["codes"]
        except Exception:
            import traceback
            traceback.print_exc()
        ov = None
        if c.WORKPLACE and c.LAST.get("ix"):
            # Workplace ab 2.0: Personen, Abschnitte und Vereinbartes kommen eindeutig aus dem Verzeichnis (daten.py)
            ix = c.LAST["ix"]
            o_ = ix.find(k["name"], "organisation")
            if o_:
                ov = ix.org_view(o_["rel"])
                out = [{"name": q["name"], "funktion": q["funktion"], "inst": "", "inst_name": o_["name"], "roles": [], "src": "kunde", "status": q["status"],
                        "project": "", "n": len(ix.items[q["rel"]].get("kontakte") or []), "last": q["letzter"], "rel": q["rel"]} for q in ov["personen"]] + \
                      [{"name": q["name"], "funktion": q["funktion"], "inst": q["org"], "inst_name": q["org"], "roles": [], "src": "projekt", "status": q["status"],
                        "project": ", ".join(q["via"]), "n": 0, "last": q["letzter"], "rel": q["rel"]} for q in ov["extern"]]
                k["codes"] = []
                by = {}
                for sc in ov["abschnitte"]:
                    n = by.setdefault(sc["daily"], {"date": sc["datum"], "path": sc["daily"], "title": sc["datum"], "secs": [], "kontakte": []})
                    tds = [daten.LINK_RE.sub(lambda m: m.group(2) or m.group(1), re.sub(r"^[-*]\s+\[.\]\s+", "", t)) for t in sc["text"] if re.match(r"^[-*]\s+\[ \]", t)]
                    pts = [daten.LINK_RE.sub(lambda m: m.group(2) or m.group(1), re.sub(r"^[-*>]\s+", "", t)) for t in sc["text"] if not re.match(r"^[-*]\s+\[.\]", t)]
                    n["secs"].append({"h": sc["h"], "p": pts[:3], "a": [], "t": tds[:3]})
                    for pr in sc["personen"]:
                        if ix.items[pr]["name"] not in n["kontakte"]:
                            n["kontakte"].append(ix.items[pr]["name"])
                notes = list(by.values())[:10]
                k["notes"] = notes
        k["people"] = out[:30]
        # Zusagen (Zusagen.md) dieses Kunden und „Vereinbart“ ohne Doppelungen mit Aufgaben und Zusagen
        names = {q["name"].lower() for q in out}
        zus = []
        for z in (d.get("zusagen") or {}).get("items") or []:
            if z.get("done"):
                continue
            src, who = z.get("src") or "", [x.strip().lower() for x in re.split(r",|und", z.get("person") or "") if x.strip()]
            if (dirs and src.startswith(tuple(dirs))) or any(n in names for n in who) or (rx and rx.search(z.get("text") or "")):
                zus.append({"mine": z["mine"], "person": z["person"], "text": z["text"], "due": z.get("due"), "since": z.get("since"), "src": src})
        k["zus"] = zus[:8]
        todo_t = [_toks(t["text"]) for t in d.get("todos") or [] if t.get("project") in pnames]
        seen = [_toks(z["text"]) for z in zus] + todo_t
        ver = []
        for n in notes:
            for sc in n["secs"]:
                for a in sc["a"]:
                    if _dupe(a, seen) or any(_dupe(a, [_toks(t)]) for t in sc["t"]):
                        continue
                    seen.append(_toks(a))
                    ver.append({"t": a, "d": n["date"], "kind": "zusage" if PROMISE.search(a) and not DECIDE.search(a) else "entscheidung"})
        k["vereinbart"] = ver[:8]
        # Gespräche
        talks = []
        for p in P:
            g = vault / p["dir"] / "Gespräche"
            if g.is_dir():
                for f in g.glob("*.md"):
                    m = re.match(r"(\d{4}-\d{2}-\d{2})", f.name)
                    talks.append({"date": m.group(1) if m else "", "title": re.sub(r"^\d{4}-\d{2}-\d{2}\s*[–-]?\s*", "", f.stem),
                                  "path": f.relative_to(vault).as_posix(), "project": p["name"]})
        talks.sort(key=lambda t: t["date"], reverse=True)
        k["talks"] = talks[:8]
        if ov is not None:
            ix = c.LAST["ix"]
            k["inst_names"] = [", ".join(x for x in (ART_NAMES.get(ov["art"], ov["art"]), ov["region"], ov["kurz"]) if x)]
            k["org"] = {f: ov.get(f, "") for f in ix.ORG_FIELDS + ("name", "rel", "notiz", "letzter")}
            k["zus"] = [{"mine": t["mine"], "person": ix.items[t["person"]]["name"] if t["person"] else "", "text": t["text"], "due": t["due"],
                         "since": None, "src": t["path"]} for t in ov["aufgaben"] if t["zusage"]][:8]
            k["vereinbart"] = [{"t": d_["text"], "d": _de_iso(d_["datum"]), "kind": "entscheidung"} for d_ in ov["entscheidungen"]][:8]
        if ov is None:
            k["inst_names"] = [(insts.get("inst") or {}).get(i, {}).get("name") or i for i in (k.get("inst") or [])]
    return kunden
