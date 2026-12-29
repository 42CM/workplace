"""Vorschau und KI-Änderung für Textdokumente und Präsentationen (ab 2.0.62).

Vorschau: Workplace wandelt die Datei in ein PDF im Datenordner (nie im Vault) und zeigt daraus Seitenbilder.
Umwandlung unter Windows mit dem installierten Office-Programm, sonst mit einem Office-Paket per Befehl soffice. Ohne beides zeigt
Workplace den reinen Text je Seite bzw. Folie.

Ändern mit KI: Vor jeder Änderung liegt eine Kopie der Datei im Cockpit-Papierkorb (Zurücknehmen dort oder
direkt im Dokument-Fenster). Die KI bearbeitet genau diese Datei an ihrem Ort.
"""
import contextlib
import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from html import unescape
from pathlib import Path

import cockpit as c

VIEW = {".docx", ".doc", ".pptx", ".ppt", ".odt", ".odp", ".rtf"}
EDIT = {".docx", ".pptx", ".md", ".txt"}
_locks = {}
_lk = threading.Lock()
_pdfium = threading.RLock()     # PDFium ist nicht threadsicher: gleichzeitige Seitenbilder vertauschten Dokumente (2.0.67)


def cache_dir():
    d = c.DATA_DIR / "vorschau"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _file(vault: Path, rel):
    if not isinstance(rel, str) or not rel or ".." in Path(rel).parts:
        raise c.Conflict("Pfad nicht erlaubt")
    f = vault / rel
    if not c.inside(vault, f) or not f.is_file():
        raise c.Conflict("Datei nicht gefunden: " + str(rel))
    return f


def _key(f: Path):
    st = f.stat()
    return hashlib.sha1(("%s|%s|%s" % (f.resolve(), st.st_mtime_ns, st.st_size)).encode("utf-8")).hexdigest()[:20]


def soffice():
    for p in ("soffice", "libreoffice"):
        w = shutil.which(p)
        if w:
            return w
    for p in ("/Applications/LibreOffice.app/Contents/MacOS/soffice", r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if os.path.exists(p):
            return p
    return None


_office_lock = threading.Lock()


def _office_pdf(f: Path, out: Path):
    """Windows: Word bzw. PowerPoint wandelt still im Hintergrund um, die Datei bleibt unverändert (schreibgeschützt geöffnet)."""
    if f.suffix.lower() in (".docx", ".doc", ".odt", ".rtf"):
        ps = ("$w=New-Object -ComObject Word.Application; $w.Visible=$false; $w.DisplayAlerts=0; try { $d=$w.Documents.Open($env:BC_IN,$false,$true,$false); "
              "$d.ExportAsFixedFormat($env:BC_OUT,17); $d.Close($false) } finally { $w.Quit() }")
    else:
        ps = ("$p=New-Object -ComObject PowerPoint.Application; try { $d=$p.Presentations.Open($env:BC_IN,$true,$false,$false); "
              "$d.SaveAs($env:BC_OUT,32); $d.Close() } finally { if ($p.Presentations.Count -eq 0) { $p.Quit() } }")
    word = f.suffix.lower() in (".docx", ".doc", ".odt", ".rtf")
    with (contextlib.nullcontext() if word else _office_lock):        # PowerPoint läuft nur einmal: sonst beendet eine Vorschau die andere
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True, text=True,
                       env=dict(os.environ, BC_IN=str(f), BC_OUT=str(out)), creationflags=0x08000000, timeout=240)
    return out.exists() and out.stat().st_size > 0


def _soffice_pdf(f: Path, out: Path):
    s = soffice()
    if not s:
        return False
    tmp = out.parent / ("tmp-" + out.stem)
    tmp.mkdir(exist_ok=True)
    try:
        # eigenes Profil: läuft auch, wenn LibreOffice gerade offen ist
        prof = (cache_dir() / "lo-profil").resolve().as_uri()
        with _office_lock:        # ein Profil verträgt nur ein laufendes LibreOffice: Vorschauen nacheinander
            subprocess.run([s, "-env:UserInstallation=" + prof, "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(f)],
                           capture_output=True, timeout=240, creationflags=0x08000000 if os.name == "nt" else 0)
        made = tmp / (f.stem + ".pdf")
        if made.exists() and made.stat().st_size > 0:
            os.replace(made, out)
            return True
        return False
    finally:
        for x in tmp.glob("*"):
            try:
                x.unlink()
            except OSError:
                pass
        try:
            tmp.rmdir()
        except OSError:
            pass


def preview_pdf(vault: Path, rel):
    """PDF der Datei aus dem Zwischenspeicher, sonst neu erzeugt. Gibt (Pfad, Schlüssel) oder löst Conflict aus."""
    f = _file(vault, rel)
    if f.suffix.lower() == ".pdf":      # ist schon ein PDF: nur die Seitenbilder kommen in den Zwischenspeicher
        return f, _key(f)
    if f.suffix.lower() not in VIEW:
        raise c.Conflict("Vorschau gibt es für Textdokumente und Präsentationen.")
    k = _key(f)
    out = cache_dir() / (k + ".pdf")
    if out.exists():
        return out, k
    with _lk:
        lock = _locks.setdefault(k, threading.Lock())
    with lock:
        if out.exists():
            return out, k
        part = cache_dir() / (k + ".teil.pdf")
        ok = False
        if os.name == "nt":
            try:
                ok = _office_pdf(f, part)
            except Exception:
                ok = False
        if not ok:
            ok = _soffice_pdf(f, part)
        if not ok:
            raise c.Conflict("Keine Bildvorschau möglich: Dafür braucht work/place ein installiertes Office-Programm. Hier der Text je Seite bzw. Folie.")
        os.replace(part, out)
    _prune()
    return out, k


def _prune(keep=800, days=30):
    """Nur der eigene Zwischenspeicher im Datenordner, nie der Vault."""
    try:
        fs = sorted((p for p in cache_dir().glob("*.*") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
        cut = time.time() - days * 86400
        for i, p in enumerate(fs):
            if i >= keep or p.stat().st_mtime < cut:
                p.unlink()
    except OSError:
        pass


def can_render():
    try:
        import pypdfium2  # noqa: F401
        return True
    except Exception:
        return False


_masse = {}        # Schlüssel der Version → (Seitenverhältnisse, Zeilen je Seite); nur im Arbeitsspeicher


def seiten_masse(pdf: Path, k, zeilen=False):
    """Seitenverhältnis (Breite durch Höhe) je Seite, auf Wunsch dazu die Textzeilen je Seite."""
    alt = _masse.get(k)
    if alt and (alt[1] is not None or not zeilen):
        return alt
    import pypdfium2 as pdfium
    with _pdfium:
        doc = pdfium.PdfDocument(str(pdf))
        try:
            verh, txt = [], [] if zeilen else None
            for i in range(len(doc)):
                w, h = doc.get_page_size(i)
                verh.append(round(w / h, 4) if w and h else 1.0)
                if zeilen:
                    page = doc[i]
                    tp = page.get_textpage()
                    txt.append([re.sub(r"\s+", " ", x).strip() for x in tp.get_text_bounded().splitlines()])
                    tp.close()
                    page.close()
        finally:
            doc.close()
    while len(_masse) > 40:
        _masse.pop(next(iter(_masse)), None)
    _masse[k] = (verh, txt)
    return _masse[k]


def ueberschrift_seiten(gliederung, zeilen):
    """Trägt bei jedem Abschnitt die Seite ein, auf der seine Überschrift steht („seite“). Zeilen eines Inhaltsverzeichnisses zählen nicht."""
    ab = 0
    for o in gliederung:
        t = re.sub(r"\s+", " ", o["titel"]).strip()
        if not t:
            continue
        for s in range(ab, len(zeilen)):
            if any(_ist_kopfzeile(z, t) for z in zeilen[s]):
                o["seite"] = ab = s
                o["seite"] += 1
                break
    return gliederung


def _ist_kopfzeile(z, titel):
    z = re.sub(r"^(?:\d+(?:\.\d+)*\.?|[A-Z]\.\d+)\s+(?=\S)", "", z) if not re.match(r"\d", titel) else z
    return z == titel or (len(z) >= 25 and len(titel) > len(z) and titel.startswith(z))      # lange Überschriften brechen um


def stelle(pdf: Path, nr, x, y):
    """Text an einer angeklickten Stelle: nr = Seite im PDF, x und y = Anteil von links und von oben (0 bis 1). Leer bei Bildern und Flächen."""
    import pypdfium2 as pdfium
    with _pdfium:
        doc = pdfium.PdfDocument(str(pdf))
        try:
            if not 1 <= nr <= len(doc):
                raise c.Conflict("Seite gibt es nicht")
            page = doc[nr - 1]
            w, h = page.get_size()
            tp = page.get_textpage()
            zeilen = []             # Stücke einer Zeile zusammenfassen: [links, unten, rechts, oben]
            for i in range(tp.count_rects()):
                a, b, d, e = tp.get_rect(i)
                z = zeilen[-1] if zeilen else None
                if z and min(e, z[3]) - max(b, z[1]) > 0.5 * min(e - b, z[3] - z[1]) and -2 <= a - z[2] < 3 * (e - b):
                    zeilen[-1] = [min(a, z[0]), min(b, z[1]), max(d, z[2]), max(e, z[3])]
                else:
                    zeilen.append([a, b, d, e])
            px, py = x * w, (1 - y) * h
            weg = [max(z[0] - px, 0, px - z[2]) + max(z[1] - py, 0, py - z[3]) for z in zeilen]
            text = ""
            if weg and min(weg) < 0.06 * max(w, h):
                n = weg.index(min(weg))
                von = bis = n
                nah = lambda u, v: abs((u[3] - u[1]) - (v[3] - v[1])) < 0.35 * (v[3] - v[1]) and abs(u[0] - v[0]) < 2 * (v[3] - v[1]) and 0 <= u[1] - v[3] + 0.4 * (v[3] - v[1]) < 0.9 * (v[3] - v[1])
                while von > 0 and n - von < 3 and nah(zeilen[von - 1], zeilen[von]):
                    von -= 1
                while bis < len(zeilen) - 1 and bis - n < 3 and nah(zeilen[bis], zeilen[bis + 1]):
                    bis += 1
                text = " ".join(tp.get_text_bounded(z[0] - 1, z[1] - 1, z[2] + 1, z[3] + 1) for z in zeilen[von:bis + 1])
            tp.close()
            page.close()
        finally:
            doc.close()
    return re.sub(r"\s+", " ", text.replace("\ufffe", "").replace("\x02", "")).strip(" •·▪–-")[:300]


def stelle_text(st, art):
    """Satz für den Auftrag an die KI: welche Stelle gemeint ist."""
    if not isinstance(st, dict):
        return ""
    try:
        nr, x, y = int(st["nr"]), float(st["x"]), float(st["y"])
    except (KeyError, TypeError, ValueError):
        return ""
    if nr < 1 or not (0 <= x <= 1 and 0 <= y <= 1):
        return ""
    t = re.sub(r"\s+", " ", str(st.get("text") or "")).strip()[:300]
    return "Gemeint ist die Stelle auf %s %d bei %d %% von links und %d %% von oben. %s\n" % (
        "Folie" if art == "folie" else "Seite", nr, round(x * 100), round(y * 100),
        "Dort steht: „%s“." % t if t else "Dort steht kein Text, gemeint ist also das Bild, die Form oder die freie Fläche.")


def page_png(pdf: Path, k, nr, width=480):
    width = max(120, min(int(width or 480), 3840))
    out = cache_dir() / ("%s-%d-%d-b.png" % (k, nr, width))    # „-b“: ältere Bilder konnten vertauscht sein, werden nicht mehr genutzt
    if out.exists():
        return out.read_bytes()
    import pypdfium2 as pdfium
    with _pdfium:
        if out.exists():
            return out.read_bytes()
        doc = pdfium.PdfDocument(str(pdf))
        try:
            if not 1 <= nr <= len(doc):
                raise c.Conflict("Seite gibt es nicht")
            page = doc[nr - 1]
            w = page.get_width() or 1
            bmp = page.render(scale=width / w)
            img = bmp.to_pil().copy()
            page.close()
        finally:
            doc.close()
        tmp = out.with_suffix(".teil")
        img.save(tmp, "PNG")          # ohne optimize: große Seiten der Ansicht „Fortlaufend“ kommen sonst spürbar später
        os.replace(tmp, out)
    return out.read_bytes()


# ---------------------------------------------------------------- Text je Seite/Folie (ohne Umwandlung)
def _xml_text(xml, para_tag):
    out = []
    for p in re.split(r"</%s>" % para_tag, xml):
        t = "".join(re.findall(r"<(?:w|a):t(?:\s[^>]*)?>([^<]*)</(?:w|a):t>", p))
        t = unescape(t).strip()
        if t:
            out.append(t)
    return out


def outline(f: Path, limit=4000):
    """[{nr, titel, text}] je Folie (pptx) bzw. je Abschnitt mit Überschrift (docx), je Eintrag höchstens limit Zeichen."""
    ext = f.suffix.lower()
    try:
        z = zipfile.ZipFile(f)
    except Exception:
        return []
    with z:
        if ext == ".pptx":
            names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
            order = _slide_order(z) or names
            res = []
            for i, n in enumerate(order, 1):
                try:
                    xml = z.read(n).decode("utf-8", "ignore")
                except KeyError:
                    continue
                paras = _xml_text(xml, "a:p")
                kopf = ""
                for sp in re.findall(r"<p:sp>.*?</p:sp>", xml, re.S):
                    if re.search(r'<p:ph\b[^>]*type="(?:title|ctrTitle)"', sp):
                        kopf = " ".join(_xml_text(sp, "a:p"))
                        break
                res.append({"nr": i, "titel": (kopf or (paras[0] if paras else ""))[:120], "text": "\n".join(paras)[:limit], "kopf": bool(kopf)})
            return res
        if ext == ".docx":
            try:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            except KeyError:
                return []
            res, cur = [], None
            for p in re.split(r"</w:p>", xml):
                t = unescape("".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", p))).strip()
                if not t:
                    continue
                head = re.search(r'<w:pStyle w:val="(?:Heading|berschrift|Titel|Title)\D*(\d?)[^"]*"', p)
                if head or cur is None:
                    cur = {"nr": len(res) + 1, "titel": t[:120], "text": "", "kopf": bool(head), "ebene": int(head.group(1) or 0) if head else 0}
                    res.append(cur)
                    if head:
                        continue
                cur["text"] = (cur["text"] + "\n" + t).strip()[:limit]
            return res
    return []


def _slide_order(z):
    """Folien in der Reihenfolge der Präsentation (presentation.xml), nicht nach Dateinamen."""
    try:
        pres = z.read("ppt/presentation.xml").decode("utf-8", "ignore")
        rels = z.read("ppt/_rels/presentation.xml.rels").decode("utf-8", "ignore")
    except KeyError:
        return []
    rid = dict(re.findall(r'Id="([^"]+)"[^>]*Target="(slides/slide\d+\.xml)"', rels))
    rid.update({a: b for b, a in re.findall(r'Target="(slides/slide\d+\.xml)"[^>]*Id="([^"]+)"', rels)})
    return ["ppt/" + rid[r] for r in re.findall(r'<p:sldId [^>]*r:id="([^"]+)"', pres) if r in rid]


def info(vault: Path, rel, want_pdf=True):
    """Alles fürs Dokument-Fenster: Seitenzahl (aus PDF) oder Text-Gliederung als Rückfall."""
    f = _file(vault, rel)
    ext = f.suffix.lower()
    res = {"rel": rel, "ext": ext[1:], "name": f.name, "mtime": f.stat().st_mtime, "pages": 0, "key": "",
           "art": "folie" if ext in (".pptx", ".ppt", ".odp") else "seite", "outline": outline(f), "error": "",
           "edit": ext in EDIT, "render": can_render(), "notes": notes(f),
           "kommentare": kommentare(f), "spuren": aenderungen_da(f)}
    if (ext in VIEW or ext == ".pdf") and want_pdf:
        try:
            pdf, k = preview_pdf(vault, rel)
            res["key"] = k
            if res["render"]:
                verh, zeilen = seiten_masse(pdf, k, ext == ".docx" and bool(res["outline"]))
                res["pages"], res["verh"] = len(verh), verh
                if zeilen:
                    ueberschrift_seiten(res["outline"], zeilen)
        except c.Conflict as ex:
            res["error"] = str(ex)
        except Exception as ex:
            res["error"] = "Vorschau fehlgeschlagen: %s" % str(ex)[:200]
    return res


def locked(f: Path):
    """Unter Windows lässt sich eine in Word/PowerPoint geöffnete Datei nicht überschreiben."""
    if os.name != "nt":
        return False
    try:
        with open(f, "r+b"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def _hist_text(hist):
    if not hist:
        return ""
    out = ["Bisheriger Verlauf zu dieser Datei (nur zur Einordnung, nicht erneut ausführen):"]
    for e in hist:
        out.append("- %s: %s → %s" % ("Frage" if e.get("modus") == "frage" else "Änderung", e.get("text", "")[:300], (e.get("msg") or "")[:300]))
    return "\n".join(out) + "\n\n"


def _wo(seiten, art):
    if not seiten:
        return ""
    wort = "Folie" if art == "folie" else "Seite"
    return "Betroffen ist nur %s %s.\n" % (wort if len(seiten) == 1 else wort + "n", ", ".join(str(s) for s in seiten))


INHALT = ("Es geht nur um den Inhalt des Textes. Die Eigenschaften im Kopf der Notiz (zwischen den ---), Dateiname, Ordner, Tags, Zuordnung und Regeln für die Ablage "
          "im Notizordner gehören nicht dazu: Merke dazu nichts an und ändere daran nichts, außer der Auftrag verlangt es ausdrücklich.")


def frage_prompt(rel, ext, frage, seiten, art, hist=(), quellen=(), ort=""):
    """Nur lesen: die KI beantwortet eine Frage zur Datei und ändert nichts."""
    lesen = {".pptx": "python-pptx", ".docx": "python-docx"}.get(ext)
    how = ("Lies die Datei mit Python und %s (falls nötig vorher `pip install %s`). " % (lesen, lesen)) if lesen else \
        ("Lies die Datei mit dem Read-Werkzeug. " if ext in (".md", ".txt") else
         "Lies die Datei, notfalls über eine Umwandlung in Text im System-Temp-Ordner. ")
    return ("Beantworte eine Frage zur Datei „%s“. Ändere dabei NICHTS: keine Datei schreiben, nichts verschieben, nichts löschen. %s\n\n"
            "%sFrage:\n%s\n\n%s"
            "Antworte auf Deutsch, kurz und konkret, mit Bezug auf Seiten bzw. Folien, wo es hilft. Keine Einleitung, keine Rückfragen."
            % (rel, how, _hist_text(hist) + quellen_text(quellen), frage.strip(), _wo(seiten, art).replace("Betroffen ist nur", "Es geht um") + ort)) + (" " + INHALT if ext == ".md" else "")


def ki_prompt(rel, ext, auftrag, seiten, art, hist=(), quellen=(), ort=""):
    wo = _wo(seiten, art).replace(".\n", ". Alles andere bleibt unverändert.\n") + ort
    tech = {
        ".docx": "Nutze Python mit python-docx (falls nötig vorher `pip install python-docx`). Ersetze Text in den vorhandenen Absätzen und Runs, "
                 "damit Formatvorlagen, Schriften, Kopf- und Fußzeilen, Tabellen und Bilder erhalten bleiben. Seitenangaben beziehen sich auf die "
                 "Druckansicht; finde die Stelle über den Text.",
        ".pptx": "Nutze Python mit python-pptx (falls nötig vorher `pip install python-pptx`). Folien zählen in der Reihenfolge der Präsentation ab 1. "
                 "Ändere Text in den vorhandenen Platzhaltern und Formen, damit Design, Layout, Farben und Bilder erhalten bleiben. "
                 "Neue Folien nur, wenn der Auftrag es verlangt, dann mit dem Layout einer vorhandenen ähnlichen Folie.",
        ".md": "Bearbeite die Datei mit dem Edit-Werkzeug, gezielt an den betroffenen Stellen. " + INHALT,
        ".txt": "Bearbeite die Datei mit dem Edit-Werkzeug, gezielt an den betroffenen Stellen.",
    }[ext]
    return _hist_text(hist) + quellen_text(quellen) + ("Ändere die bestehende Datei „%s“ inhaltlich nach diesem Auftrag:\n\n%s\n\n%s\n"
            "Regeln:\n- Bearbeite genau diese Datei an ihrem Ort. Lege keine neue Datei an, benenne nichts um und lösche nichts.\n"
            "- Eine Sicherung der Datei hat work/place schon angelegt.\n- %s\n"
            "- Ändere nur, was der Auftrag verlangt. Schreibe sachlich und im Stil des vorhandenen Textes.\n"
            "- Hilfsdateien nur im System-Temp-Ordner, nicht im Vault.\n"
            "- Schreib am Ende genau eine Zeile: „GEÄNDERT: <was du geändert hast, ein Satz>“ oder „NICHT GEÄNDERT: <Grund>“."
            % (rel, auftrag.strip(), wo, tech))


# ---------------------------------------------------------------- Sprechernotizen, Folien ordnen (ab 2.0.64)
def _rels(z, part):
    """Beziehungen eines Teils: Id → Ziel (relativ zum Teil aufgelöst)."""
    d, n = part.rsplit("/", 1)
    try:
        xml = z.read("%s/_rels/%s.rels" % (d, n)).decode("utf-8", "ignore")
    except KeyError:
        return {}
    out = {}
    for m in re.finditer(r"<Relationship\b[^>]*>", xml):
        tag = m.group(0)
        i, t = re.search(r'Id="([^"]+)"', tag), re.search(r'Target="([^"]+)"', tag)
        if i and t:
            parts = (d + "/" + t.group(1)).split("/")
            res = []
            for p in parts:
                if p == "..":
                    res and res.pop()
                elif p and p != ".":
                    res.append(p)
            out[i.group(1)] = "/".join(res)
    return out


def notes(f: Path):
    """Sprechernotizen je Folie in der Reihenfolge der Präsentation: [{nr, text, hidden}]."""
    if f.suffix.lower() != ".pptx":
        return []
    try:
        z = zipfile.ZipFile(f)
    except Exception:
        return []
    out = []
    with z:
        for i, s in enumerate(_slide_order(z), 1):
            try:
                sx = z.read(s).decode("utf-8", "ignore")
            except KeyError:
                continue
            hidden = bool(re.search(r'<p:sld\b[^>]*\sshow="(0|false)"', sx))
            txt = ""
            for tgt in _rels(z, s).values():
                if "notesSlides/" in tgt:
                    try:
                        nx = z.read(tgt).decode("utf-8", "ignore")
                    except KeyError:
                        break
                    for sp in re.findall(r"<p:sp>.*?</p:sp>", nx, re.S):
                        if 'type="body"' in sp:
                            txt = "\n".join(_xml_text(sp, "a:p"))
                    break
            out.append({"nr": i, "text": txt[:3000], "hidden": hidden})
    return out


def _rewrite(f: Path, changes):
    """Schreibt eine neue Version der Zip-Datei mit geänderten Teilen (changes: Name → Bytes), atomar."""
    tmp = f.with_name(f.name + ".workplace-tmp")
    with zipfile.ZipFile(f) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for it in zin.infolist():
            data = changes.get(it.filename)
            zout.writestr(it, data if data is not None else zin.read(it.filename))
    os.replace(tmp, f)


def slides_move(f: Path, nr, to):
    """Folie nr (ab 1) an Position to verschieben: nur die Reihenfolge in presentation.xml."""
    with zipfile.ZipFile(f) as z:
        pres = z.read("ppt/presentation.xml").decode("utf-8")
    m = re.search(r"(<p:sldIdLst>)(.*?)(</p:sldIdLst>)", pres, re.S)
    if not m:
        raise c.Conflict("Folienliste nicht gefunden.")
    ids = re.findall(r"<p:sldId\b[^>]*/>", m.group(2))
    if not (1 <= nr <= len(ids)) or not (1 <= to <= len(ids)):
        raise c.Conflict("Diese Folie gibt es nicht.")
    it = ids.pop(nr - 1)
    ids.insert(to - 1, it)
    pres = pres[:m.start(2)] + "".join(ids) + pres[m.end(2):]
    _rewrite(f, {"ppt/presentation.xml": pres.encode("utf-8")})


def slides_hide(f: Path, nr, hide=True):
    """Folie ausblenden oder wieder zeigen (show-Attribut der Folie), der Inhalt bleibt."""
    with zipfile.ZipFile(f) as z:
        order = _slide_order(z)
        if not 1 <= nr <= len(order):
            raise c.Conflict("Diese Folie gibt es nicht.")
        part = order[nr - 1]
        sx = z.read(part).decode("utf-8")
    sx = re.sub(r'(<p:sld\b[^>]*?)\s+show="[^"]*"', r"\1", sx, count=1)
    if hide:
        sx = re.sub(r"<p:sld\b", '<p:sld show="0"', sx, count=1)
    _rewrite(f, {part: sx.encode("utf-8")})


def uebersetzt_name(f: Path, code):
    """Freier Name für die Übersetzung neben dem Original, z. B. „Name (EN).pptx“. Überschreibt nie."""
    base = "%s (%s)" % (f.stem, code)
    out, n = f.with_name(base + f.suffix), 2
    while out.exists():
        out, n = f.with_name("%s %d%s" % (base, n, f.suffix)), n + 1
    return out


def quellen_text(quellen):
    if not quellen:
        return ""
    return ("Nutze diese Dateien aus dem Vault als Grundlage (nur lesen, nicht ändern):\n" +
            "\n".join("- %s" % q for q in quellen) + "\n\n")


def kommentare(f: Path):
    """Kommentare in der Datei (Textdokument: word/comments.xml, Präsentation: alte und neue Kommentar-Teile)."""
    ext = f.suffix.lower()
    try:
        z = zipfile.ZipFile(f)
    except Exception:
        return []
    out = []
    with z:
        names = z.namelist()
        if ext == ".docx" and "word/comments.xml" in names:
            xml = z.read("word/comments.xml").decode("utf-8", "ignore")
            for m in re.finditer(r'<w:comment\b([^>]*)>(.*?)</w:comment>', xml, re.S):
                a = re.search(r'w:author="([^"]*)"', m.group(1))
                t = " ".join(_xml_text(m.group(2), "w:p"))
                if t:
                    out.append({"nr": 0, "autor": unescape(a.group(1)) if a else "", "text": t[:600]})
        elif ext == ".pptx":
            order = _slide_order(z)
            for i, s in enumerate(order, 1):
                for tgt in _rels(z, s).values():
                    if "comments/" in tgt and tgt in names:
                        xml = z.read(tgt).decode("utf-8", "ignore")
                        for body in re.findall(r"<(?:p:text|p188:txBody)\b[^>]*>(.*?)</(?:p:text|p188:txBody)>", xml, re.S):
                            t = re.sub(r"<[^>]+>", " ", body) if "<a:t" not in body else " ".join(_xml_text(body, "a:p"))
                            t = unescape(re.sub(r"\s+", " ", t)).strip()
                            if t:
                                out.append({"nr": i, "autor": "", "text": t[:600]})
    return out[:80]


def aenderungen_da(f: Path):
    """Enthält das Textdokument nachverfolgte Änderungen (Einfügungen oder Löschungen)?"""
    if f.suffix.lower() != ".docx":
        return False
    try:
        with zipfile.ZipFile(f) as z:
            x = z.read("word/document.xml").decode("utf-8", "ignore")
        return bool(re.search(r"<w:(ins|del)\b", x))
    except Exception:
        return False
