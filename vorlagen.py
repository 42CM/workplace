"""
Vorlagen und Werkstatt: eigene und Kunden-Vorlagen für Word und PowerPoint, Auftrag an Claude zum Erstellen
von Präsentationen und Papieren, PDF-Export. Liest den Vault; schreibt nur neue Dateien (Uploads, Ergebnisse).
"""
import datetime as dt
import os
import re
import subprocess
from pathlib import Path

import cockpit as c
import controlling

TPL_EXT = {".potx": "ppt", ".pptx": "ppt", ".dotx": "word", ".docx": "word", ".dotm": "word", ".xltx": "excel", ".xlsx": "excel"}
DOC_EXT = (".pptx", ".docx", ".pdf", ".xlsx")
KINDS = {
    "praesentation": ("Präsentation", "pptx", "eine PowerPoint-Präsentation (.pptx)"),
    "konzept": ("Konzept / Bericht", "docx", "ein Word-Dokument (.docx), Art: Konzept oder Bericht"),
    "brief": ("Brief", "docx", "einen Brief als Word-Dokument (.docx)"),
    "protokoll": ("Protokoll", "docx", "ein Protokoll als Word-Dokument (.docx)"),
    "angebot": ("Angebot", "docx", "ein Angebot als Word-Dokument (.docx)"),
    "memo": ("Kurzpapier / Memo", "docx", "ein kurzes Papier als Word-Dokument (.docx), höchstens zwei Seiten"),
}


def own_dir(vault: Path, cfg):
    """Ordner mit den eigenen Vorlagen (Firma). Einstellung, sonst ein üblicher Ort, sonst <Cockpit>/Vorlagen."""
    v = str((cfg.get("app") or {}).get("tpl_dir") or "").replace("\\", "/").strip().strip("/")
    if v and ".." not in Path(v).parts and not Path(v).is_absolute() and not re.match(r"^[A-Za-z]:", v):     # nur Ordner im Vault
        return v
    for cand in ("05 Ressourcen/Vorlagen", "Ressourcen/Vorlagen", c.PATHS["cockpit"] + "/Vorlagen", "Vorlagen"):
        if (vault / cand).is_dir():
            return cand
    return c.PATHS["cockpit"] + "/Vorlagen"


def shared_dir(vault: Path, cfg):
    """Folder for the documents of all projects (terms, evidence, templates for offers and invoices): the setting, an existing „Controlling“ next to the projects, else the name for a new one.
    In a vault with numbered folders the new one gets the first free number after the projects."""
    v = controlling.settings(cfg)["folder"]
    if v:
        return v
    home = Path(c.PATHS["projects"])
    names = sorted(p.name for p in (vault / home.parent).iterdir() if p.is_dir()) if (vault / home.parent).is_dir() else []
    name = next((n for n in names if re.fullmatch(r"(\d+ )?Controlling", n)), "")
    no = re.match(r"(\d+) ", home.name)
    if not name and no:
        used = {int(m[1]) for m in (re.match(r"(\d+) ", n) for n in names) if m}
        name = "%0*d Controlling" % (len(no[1]), next(i for i in range(int(no[1]) + 1, 10 ** 6) if i not in used))
    return (home.parent / (name or "Controlling")).as_posix()


def client_folder(vault: Path, kunde):
    """Folder of an organisation below the projects. One rule for the whole app: workplace.kunde_dir knows other names of the organisation."""
    import workplace       # imports this module's neighbours, so only when needed
    return "%s/%s" % (c.PATHS["projects"], workplace.kunde_dir(vault, str(kunde or "").strip()) or "_")


def kunde_dir(vault: Path, cfg, kunde):
    """The one folder with the templates of an organisation. Every upload button and every choice of a template goes through here.
    The own organisation has no second place: its templates are the own templates."""
    import workplace
    if workplace.org_is_own(vault, kunde):
        return own_dir(vault, cfg)
    return client_folder(vault, kunde) + "/Vorlagen"


def _guide(folder: Path):
    """Anleitung im Vorlagenordner, z. B. „! Vorlagen.md“: Claude liest sie zuerst."""
    if not folder.is_dir():
        return ""
    g = sorted(p.name for p in folder.glob("*.md") if p.name.startswith("!") or "anleitung" in p.name.lower() or "vorlagen" in p.name.lower())
    return g[0] if g else ""


def list_dir(vault: Path, rel, roles=None):
    f = vault / rel
    out = []
    if f.is_dir():
        for p in sorted(f.iterdir(), key=lambda x: x.name.lower()):
            k = TPL_EXT.get(p.suffix.lower())
            if p.is_file() and k and not p.name.startswith("~$"):
                r = "%s/%s" % (rel, p.name)
                out.append({"rel": r, "name": p.name, "kind": k, "kb": round(p.stat().st_size / 1024), "role": (roles or {}).get(r, "")})
    return {"dir": rel, "exists": f.is_dir(), "files": out, "guide": ("%s/%s" % (rel, _guide(f))) if _guide(f) else ""}


def status(vault: Path, cfg, kunde=""):
    A = cfg.get("app") or {}
    roles = A.get("tpl_roles") or {}
    own = list_dir(vault, own_dir(vault, cfg), roles)
    own["files"] += [dict(f, role=f["role"] or "angebot") for f in list_dir(vault, shared_dir(vault, cfg) + "/Angebotsvorlagen", roles)["files"]]     # gemeinsamer Ordner aus Controlling › Dokumente
    res = {"own": own, "company": A.get("company", ""), "kinds": [{"k": k, "t": v[0], "ext": v[1]} for k, v in KINDS.items()]}
    if kunde:
        res["kunde"] = list_dir(vault, kunde_dir(vault, cfg, kunde), roles)
    return res


def tpl_best(files, kind):
    """Passendste Vorlage für eine Dokumentart (gleiche Regeln wie tplBest in der Oberfläche). None, wenn keine passt."""
    want = "ppt" if KINDS.get(kind, ("", "pptx"))[1] == "pptx" else "word"
    role = {"praesentation": "ppt", "konzept": "konzept", "angebot": "angebot", "memo": "konzept", "brief": "brief", "protokoll": "protokoll"}.get(kind)
    kw = {"praesentation": r"master|vorlage|template|design", "konzept": r"konzept|bericht", "angebot": r"angebot|konzept",
          "memo": r"memo|kurzpapier|konzept", "brief": r"brief", "protokoll": r"protokoll"}.get(kind)
    L = [f for f in files or [] if f.get("kind") == want]

    def sc(f):
        n = f.get("name") or f.get("rel") or ""
        return ((100 if f.get("role") == role else 0) + (0 if f.get("role") == "" else -5) + (20 if kw and re.search(kw, n, re.I) else 0)
                + (10 if re.search(r"\.(potx|dotx)$", f.get("rel") or "", re.I) else 0) + (8 if re.search(r"master|vorlage|template", n, re.I) else 0)
                - (15 if re.search(r"abschluss|bibliothek|guideline|beispiel|muster|folienbib|anhang|qr|vcard", n, re.I) else 0))
    return max(L, key=sc) if L else None


def recent_docs(vault: Path, days=60, limit=30):
    base = vault / c.PATHS["projects"]
    since = (dt.datetime.now() - dt.timedelta(days=days)).timestamp()
    out = []
    for root, dirs, names in os.walk(base, onerror=lambda e: None):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("_archiv", "vorlagen")]
        for nm in names:
            if nm.lower().endswith(DOC_EXT) and not nm.startswith("~$"):
                p = Path(root) / nm
                try:
                    mt = p.stat().st_mtime
                except OSError:
                    continue
                if mt >= since:
                    rel = p.relative_to(vault).as_posix()
                    parts = rel.split("/")
                    out.append({"rel": rel, "name": nm, "mtime": dt.datetime.fromtimestamp(mt).isoformat(timespec="minutes"),
                                "kunde": c.ordner_kunde(parts[1]) if len(parts) > 2 else "", "pdf": (p.with_suffix(".pdf")).exists()})
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out[:limit]


_VB = {"at": 0.0, "vault": "", "files": []}
VB_KW = {"praesentation": r"präsentation|praesentation|folien|vortrag|workshop|impuls|deck",
         "konzept": r"konzept|bericht|strategie|studie|leitfaden|fahrplan|roadmap",
         "angebot": r"angebot|kalkulation|leistungsbeschreibung",
         "memo": r"memo|kurzpapier|positionspapier|vermerk|thesen",
         "brief": r"brief|anschreiben|schreiben an",
         "protokoll": r"protokoll|niederschrift|ergebnis"}
_STOP = {"und", "der", "die", "das", "für", "mit", "von", "zur", "zum", "des", "den", "dem", "ein", "eine", "neu", "neue", "entwurf", "fassung", "stand"}


def _vb_files(vault: Path):
    """Alle Word- und PowerPoint-Dateien unter Projekte (10 Minuten zwischengespeichert)."""
    import time
    if _VB["vault"] == str(vault) and time.time() - _VB["at"] < 600:
        return _VB["files"]
    base = vault / c.PATHS["projects"]
    out = []
    for root, dirs, names in os.walk(base, onerror=lambda e: None):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("_archiv", "vorlagen", "aussortiert")]
        for nm in names:
            low = nm.lower()
            if low.endswith((".pptx", ".docx")) and not nm.startswith("~$"):
                p = Path(root) / nm
                try:
                    mt = p.stat().st_mtime
                except OSError:
                    continue
                out.append({"rel": p.relative_to(vault).as_posix(), "name": nm, "mt": mt})
    _VB.update(at=time.time(), vault=str(vault), files=out)
    return out


def vorbilder(vault: Path, kind, title="", kunde="", limit=3):
    """Baukasten: die besten früheren Dokumente gleicher Art als Vorbild für Aufbau und Argumentation.
    Bewertet Dateiart, Wörter im Namen, Übereinstimmung mit dem Titel und Alter. Eigene Kundenordner zuerst nicht bevorzugt,
    damit auch Gutes aus anderen Projekten auftaucht."""
    ext = "." + KINDS.get(kind, ("", "pptx"))[1]
    kw = VB_KW.get(kind)
    toks = {w for w in re.findall(r"[a-zäöüß0-9]{4,}", (title or "").lower()) if w not in _STOP}
    import time
    now = time.time()
    seen, L = set(), []
    for f in _vb_files(vault):
        if not f["name"].lower().endswith(ext):
            continue
        n = f["name"].lower()
        stem = re.sub(r"^\d{2,4}-\d{2}-\d{2}[_ ]+", "", Path(n).stem)
        for _ in range(3):      # „V2 (2)“, „V2 final“, „v1.2“: Versionen desselben Dokuments
            stem = re.sub(r"[\s_-]*\(\d+\)$|[\s_-]+(fassung|v)\s*\d+(\.\d+)*$|[\s_-]+(final|endfassung)$", "", stem).strip()
        if stem in seen:        # mehrere Versionen derselben Datei: nur die neueste zählt
            continue
        words = set(re.findall(r"[a-zäöüß0-9]{4,}", n))
        hit = toks & words
        sc = (30 if kw and re.search(kw, n) else 0) + 12 * len(hit) + max(0, 10 - (now - f["mt"]) / 86400 / 36)
        if re.search(r"entwurf|test|kopie|alt\b|~", n):
            sc -= 8
        if sc < 25:
            continue
        why = ("passt zu „%s“" % ", ".join(sorted(hit)[:2])) if hit else ("gleiche Art")
        L.append((sc, f["mt"], stem, {"rel": f["rel"], "name": f["name"], "why": why,
                                      "date": dt.date.fromtimestamp(f["mt"]).strftime("%d.%m.%Y")}))
    L.sort(key=lambda x: (-x[0], -x[1]))
    out = []
    for sc, mt, stem, d in L:
        if stem in seen:
            continue
        seen.add(stem)
        out.append(d)
        if len(out) >= limit:
            break
    return out


def kunde_docs(vault: Path, kunde, projects=(), limit=14):
    """Dokumente, die für einen Kunden entstanden sind, egal wie alt: im Kundenordner und in den Ordnern seiner Projekte.
    So sieht man beim Erstellen, worauf man aufsetzen kann."""
    kunde = (kunde or "").strip()
    if not kunde:
        return []
    base = vault / c.PATHS["projects"]
    short = re.sub(r"\s*\(.*?\)", "", kunde).strip().casefold()
    dirs = set()
    if (base / kunde).is_dir():
        dirs.add(base / kunde)
    try:
        for d in base.iterdir():
            n = d.name.casefold()
            if d.is_dir() and short and (n == short or (len(short) >= 4 and (short in n or n in short) and len(n) >= 4)):
                dirs.add(d)
    except OSError:
        pass
    for p in projects or []:
        if p.get("kunde") == kunde and p.get("dir") and (vault / p["dir"]).is_dir() and c.inside(vault, vault / p["dir"]):
            dirs.add(vault / p["dir"])
    seen, out = set(), []
    for top in dirs:
        for root, ds, names in os.walk(top, onerror=lambda e: None):
            ds[:] = [d for d in ds if not d.startswith(".") and d.lower() not in ("_archiv", "vorlagen")]
            for nm in names:
                if nm.lower().endswith(DOC_EXT) and not nm.startswith("~$"):
                    p = Path(root) / nm
                    rel = p.relative_to(vault).as_posix()
                    if rel in seen:
                        continue
                    seen.add(rel)
                    try:
                        mt = p.stat().st_mtime
                    except OSError:
                        continue
                    out.append({"rel": rel, "name": nm, "mtime": dt.datetime.fromtimestamp(mt).isoformat(timespec="minutes"),
                                "kunde": kunde, "pdf": p.with_suffix(".pdf").exists()})
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out[:limit]


def out_dir(vault: Path, kunde, project_dir):
    if project_dir and (vault / project_dir).is_dir() and c.inside(vault, vault / project_dir):
        return project_dir.rstrip("/") + "/Dokumente"
    folder = client_folder(vault, kunde) if kunde else ""
    if folder and (vault / folder).is_dir() and c.inside(vault / c.PATHS["projects"], vault / folder):
        return folder + "/Dokumente"
    return c.PATHS["cockpit"] + "/Dokumente"


def safe_name(s):
    s = re.sub(r'[/\\|]', " ", s or "")                 # „Vorlage/Entwurf“ -> „Vorlage Entwurf“, Wörter kleben nicht
    s = re.sub(r'[<>:"?*\x00-\x1f]', "", s).strip()
    return re.sub(r"\s+", " ", s)[:80] or "Dokument"


def build_prompt(vault: Path, cfg, req, kontext=""):
    """Auftrag an Claude: was, für wen, welche Vorlage, welche Quellen, wohin, wie gut."""
    A = cfg.get("app") or {}
    kind = req.get("kind") if req.get("kind") in KINDS else "praesentation"
    label, ext, what = KINDS[kind]
    kunde, proj = (req.get("kunde") or "").strip(), (req.get("project") or "").strip()
    title = safe_name(req.get("title") or label)
    today = dt.date.today()
    od = req.get("place") or out_dir(vault, kunde, req.get("project_dir") or "")
    fname = "%s_%s.%s" % (today.strftime("%y-%m-%d"), title, ext)
    n = 2
    belegt = set(req.get("belegt") or [])  # Namen, die wartende Aufträge schon bekommen haben
    while (vault / od / fname).exists() or (Path(od) / fname).as_posix() in belegt:   # nie überschreiben: freien Namen schon hier wählen, damit die App ihn kennt (PDF)
        fname = "%s_%s (%d).%s" % (today.strftime("%y-%m-%d"), title, n, ext)
        n += 1
    tpl = (req.get("template") or "").strip()
    if tpl and not c.inside(vault, vault / tpl):
        raise c.Conflict("Die Vorlage muss im Vault liegen.")
    src = req.get("tpl_source") or ("ohne" if not tpl else "eigene")
    L = ["Erstelle %s." % what, "", "## Auftrag", "Titel oder Thema: %s" % title]
    if kunde:
        L.append("Für: %s%s" % (kunde, (", Projekt " + proj) if proj else ""))
    if req.get("event"):
        L.append("Anlass: Termin %s" % req["event"])
    for k, lab in (("audience", "Zielgruppe"), ("scope", "Umfang"), ("tone", "Ton"), ("due", "Fertig bis")):
        if (req.get(k) or "").strip():
            L.append("%s: %s" % (lab, req[k].strip()))
    L += ["", "Meine Anweisung (oft diktiert, darf umgangssprachlich sein, nimm den Sinn, nicht den Wortlaut):", '"""', (req.get("brief") or "").strip() or "(keine weiteren Angaben)", '"""', ""]
    base_doc = (req.get("base") or "").strip()
    if base_doc and c.inside(vault, vault / base_doc) and (vault / base_doc).is_file():
        L += ["## Grundlage", "Setze auf diesem Dokument auf: `%s`. Lies es zuerst (Word, PowerPoint und PDF mit Python). Übernimm Aufbau und gute Teile, "
              "bring Inhalte auf den neuen Stand und passe sie an den Auftrag an. Das Original bleibt unverändert, du arbeitest auf einer Kopie." % base_doc, ""]
    L.append("## Vorlage")
    if tpl:
        folder = tpl.rsplit("/", 1)[0]
        guide = _guide(vault / folder)
        who = "meines Kunden %s" % kunde if src == "kunde" else "meiner Firma%s" % (" " + A["company"] if A.get("company") else "")
        L.append("Nimm die Vorlage %s: `%s`. Arbeite auf einer Kopie, das Original bleibt unverändert." % (who, tpl))
        if guide:
            L.append("Lies vorher die Anleitung `%s/%s` und baue genau so, wie sie es beschreibt (Startdatei, Layouts, Farben, Schriften, Bildquellen)." % (folder, guide))
        if src == "kunde":
            L.append("Es ist ein Dokument im Erscheinungsbild des Kunden: keine Logos, Farben oder Fußzeilen meiner Firma verwenden.")
    else:
        L.append("Keine Vorlage gewählt: schlichtes, sauberes Layout, eine Schriftart, wenige Farben.")
    L += ["", "## Quellen aus dem Vault", "Lies diese Dateien, bevor du schreibst. Nutze nur Inhalte daraus und aus meiner Anweisung. Erfinde keine Zahlen, Namen oder Zusagen; markiere Lücken sichtbar als [offen: …]."]
    for p in req.get("sources") or []:
        L.append("- `%s`" % p)
    if any(str(p).endswith(".md") for p in req.get("sources") or []):
        L.append("Bei Notizen zählt nur der Inhalt. Frontmatter, Tags, Dateiname und Ordner gehören nicht ins Dokument.")
    if req.get("plan_facts"):
        L += ["", "## Stand aus dem Projektmanagement (%s)" % today.strftime("%d.%m.%Y"),
              "Diese Angaben kommen aus der Datenbank und gelten, wenn eine Notiz etwas anderes sagt. Nenne Zahlen, Termine und Messwerte genau so und nur, wenn sie zum Auftrag passen. "
              "Ein Statusbericht nennt am Anfang Fortschritt, nächsten Meilenstein, Abweichungen vom ursprünglichen Termin und die Messwerte der Ziele, danach die Ergebnisse je Arbeitspaket. "
              "Die Datei „Projektplan …“ im Projektordner enthält zusätzlich interne Angaben zu Personentagen und Team. Übernimm sie nicht in Dokumente für andere.", "", req["plan_facts"]]
    if req.get("offer_facts"):
        L += ["", "## Inhalt des Angebots", "Dieses Angebot ist im Projektmanagement berechnet. Übernimm Nummer, Leistungen, Tage, Beträge, Termine und Bedingungen unverändert und vollständig, rechne nichts neu. "
              "Du darfst Ausgangslage und Beschreibungen besser formulieren. Stellen mit [offen: …] bleiben sichtbar offen.", "", req["offer_facts"]]
    elif proj:
        L += ["", "Mein Honorar gehört nicht in dieses Dokument: Nenne keinen Tagessatz, keinen Angebotspreis, keine Obergrenze und keine Personentage aus Angeboten oder aus der Datei „Projektplan …“. "
              "Das Projektbudget des Kunden ist etwas anderes und darf genannt werden, wenn es zum Auftrag passt."]
    vb = [p for p in (req.get("vorbilder") or []) if isinstance(p, str)][:4]
    if vb:
        L += ["", "## Vorbilder aus früheren Arbeiten",
              "Diese Dokumente sind gut gelungen. Übernimm daraus Aufbau, Gliederung, Tonfall und Argumentationslinie, "
              "aber keine Inhalte, Zahlen oder Namen anderer Kunden (Word und PowerPoint darfst du mit Python auslesen):"]
        L += ["- `%s`" % p for p in vb]
    pdir = (req.get("project_dir") or "").strip()
    if pdir:
        L += ["", "Projektordner: `%s`. Sieh dir dort alles an, was zum Auftrag passt (Projektnotiz, Gespräche, Artefakte, Dokumente; "
              "Word-, PowerPoint- und PDF-Dateien darfst du mit Python auslesen)." % pdir]
    if req.get("vault_wide"):
        L += ["", "## Weiteres Wissen aus dem ganzen Vault",
              "Du darfst zusätzlich im ganzen Vault (dein Arbeitsordner%s) suchen (Glob, Grep), wenn es dem Auftrag hilft: ähnliche Projekte und frühere Dokumente, "
              "Ressourcen, Profil, Bücher. Gib dem Projekt Vorrang, nimm aus anderen Projekten nur Übertragbares und nichts Vertrauliches eines anderen Kunden. "
              "Nenne am Ende die Dateien von außerhalb des Projekts, die du genutzt hast." % ""]
    if kontext:
        L += ["", "Kurzstand aus dem Cockpit:", kontext.strip()]
    if A.get("style_file"):
        L += ["", "Schreibregeln: `%s`" % A["style_file"]]
    hint = A.get("doc_hint_pptx" if ext == "pptx" else "doc_hint_docx") or ""
    if hint and not tpl:
        L.append("Hinweis: " + hint)
    L += ["", "## So entsteht ein sehr gutes Ergebnis",
          "1. Erst denken: Ziel, Kernaussage und Gliederung festlegen (bei Folien: eine Aussage pro Folie, als ganzer Satz im Titel).",
          "2. Dann bauen: wenig Text, klare Struktur, Grafiken und Schaubilder statt Aufzählungswüsten, wo es passt.",
          "3. Bearbeitbar bleiben: native Formen und Textfelder, Pfeile als ein Objekt, Textfelder eng am Text, Text vertikal mittig; ich korrigiere später selbst in PowerPoint oder Word.",
          "4. Prüfen: Datei als Bild oder PDF rendern und ansehen, Überläufe, Überlappungen und leere Platzhalter beheben.",
          "", "## Ablage",
          "Speichere unter `%s/%s` (Ordner anlegen, falls er fehlt; vorhandene Dateien nie überschreiben, sonst Namen mit (2) ergänzen)." % (od, fname)]
    if req.get("pdf"):
        L.append("Lege zusätzlich eine PDF-Version mit gleichem Namen daneben.")
    L += ["Ändere keine bestehenden Notizen.", "", "Antworte am Ende kurz: Pfad der Datei, Gliederung in Stichworten, was noch offen ist."]
    return "\n".join(L), "%s/%s" % (od, fname)


def pdf_export(vault: Path, rel):
    """PDF über das installierte Word bzw. PowerPoint (Windows). Überschreibt keine vorhandene PDF."""
    f = (vault / rel).resolve()
    try:
        f.relative_to(vault.resolve())
    except ValueError:
        raise c.Conflict("Die Datei liegt nicht im Vault.")
    if not f.is_file():
        raise c.Conflict("Datei nicht gefunden: " + rel)
    ext = f.suffix.lower()
    if ext not in (".docx", ".pptx", ".doc", ".ppt"):
        raise c.Conflict("PDF-Export gibt es für Word- und PowerPoint-Dateien.")
    out = f.with_suffix(".pdf")
    i = 2
    while out.exists():
        out = f.with_name("%s (%d).pdf" % (f.stem, i))
        i += 1
    if os.name != "nt":
        soff = next((p for p in ("soffice", "libreoffice") if subprocess.run(["which", p], capture_output=True).returncode == 0), None)
        if not soff:
            raise c.Conflict("PDF-Export braucht Word/PowerPoint unter Windows oder LibreOffice.")
        tmp = out.parent / ".pdf-tmp"
        tmp.mkdir(exist_ok=True)
        subprocess.run([soff, "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(f)], capture_output=True, timeout=180)
        made = tmp / (f.stem + ".pdf")
        if not made.exists():
            raise c.Conflict("PDF konnte nicht erzeugt werden.")
        made.rename(out)
        tmp.rmdir()
        return out.relative_to(vault.resolve()).as_posix()
    if ext in (".docx", ".doc"):
        ps = ("$w=New-Object -ComObject Word.Application; $w.Visible=$false; try { $d=$w.Documents.Open($env:BC_IN,$false,$true); "
              "$d.ExportAsFixedFormat($env:BC_OUT,17); $d.Close($false) } finally { $w.Quit() }")
    else:
        ps = ("$p=New-Object -ComObject PowerPoint.Application; try { $d=$p.Presentations.Open($env:BC_IN,$true,$false,$false); "
              "$d.SaveAs($env:BC_OUT,32); $d.Close() } finally { if ($p.Presentations.Count -eq 0) { $p.Quit() } }")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True, text=True,
                       env=dict(os.environ, BC_IN=str(f), BC_OUT=str(out)), creationflags=0x08000000, timeout=240)
    if not out.exists():
        raise c.Conflict("PDF nicht erstellt. Ist Word bzw. PowerPoint installiert? " + (r.stderr or "").strip()[:200])
    return out.relative_to(vault.resolve()).as_posix()
