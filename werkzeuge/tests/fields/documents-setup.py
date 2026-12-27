"""Ausgangslage für die Feldtests „documents“: Vorlagen, Dateien mit Kommentaren, Notizen und Sonderarten, dazu Antworten der Platzhalter-KI.
Aufruf: python3 -I documents-setup.py <arbeitsordner>"""
import sys, zipfile, re, os
from pathlib import Path
from docx import Document
from pptx import Presentation
W = Path(sys.argv[1]).resolve(); assert (W / "teststand.txt").exists()
V = W / "vault"
own, kd = V / "System/Vorlagen", V / "Projekte/Landkreis Beispiel/Vorlagen"
dok = V / "Projekte/Beratungshaus Muster/Vortrag Datenkultur/Dokumente"
for d in (own, kd):
    d.mkdir(parents=True, exist_ok=True)
def pp(f, titles=("Musterfolie",)):
    p = Presentation()
    for t in titles:
        s = p.slides.add_slide(p.slide_layouts[1]); s.shapes.title.text = t; s.placeholders[1].text = "Beispielpunkt zu " + t
    p.save(str(f)); return p
def dd(f, text="Beispieltext"):
    d = Document(); d.add_heading(Path(f).stem, 1); d.add_paragraph(text); d.save(str(f))
pp(own / "Firma Master.pptx"); pp(own / "Firma Folienbibliothek.pptx"); dd(own / "Konzept Vorlage.docx"); dd(own / "Brief Vorlage.docx")
pp(kd / "Landkreis Master.pptx"); (kd / "! Vorlagen.md").write_text("# Anleitung\n\nBlau und weiss.\n", encoding="utf-8")
# Sprechernotizen: Folien 1 bis 5 haben eine, Folie 6 nicht
f = dok / "Teststand Folien.pptx"; p = Presentation(str(f))
for i, s in enumerate(list(p.slides)[:5], 1):
    s.notes_slide.notes_text_frame.text = "Notiz zu Folie %d <b>&\"ä" % i
s = p.slides.add_slide(p.slide_layouts[6]); t = s.shapes.add_textbox(100000, 100000, 5000000, 900000); t.text_frame.text = "Diese Folie hat keine eigene Überschrift, nur Text"
p.save(str(f))
# Textdokument mit zwei Kommentaren, einer nachverfolgten Änderung und einem sehr langen Satz
c = dok / "Mit Kommentaren.docx"; d = Document(); d.add_heading("Kommentiertes Papier", 1); d.add_paragraph("Der Zeitplan ist abgestimmt."); d.add_paragraph("Ein Satz " + "mit vielen Wörtern " * 16 + "endet hier."); d.save(str(c))
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
z = zipfile.ZipFile(c); parts = {n: z.read(n) for n in z.namelist()}; z.close()
parts["word/comments.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:comments %s>' % NS + "".join('<w:comment w:id="%d" w:author="Erika Musterfrau" w:date="2026-12-01T10:00:00Z" w:initials="EM"><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:comment>' % (i, t) for i, t in enumerate(("Bitte Termin nennen", "Quelle fehlt &lt;b&gt;"))) + "</w:comments>").encode()
parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(b"</Types>", b'<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/></Types>')
parts["word/_rels/document.xml.rels"] = parts["word/_rels/document.xml.rels"].replace(b"</Relationships>", b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/></Relationships>')
with zipfile.ZipFile(c, "w", zipfile.ZIP_DEFLATED) as z:
    for n, b in parts.items(): z.writestr(n, b)
dd(V / "Projekte/Stadt Musterstadt" / "Zwischenstand Musterstadt.docx")
(dok / "Unterordner").mkdir(exist_ok=True)
(dok / "Unterordner" / "Liste <b> & Größe.txt".replace("<b>", "b")).write_text("Eins; Zwei\nÄÖÜ <b>&\"\n", encoding="utf-8")
pp(dok / "Unterordner" / "Andere Fassung.pptx", ("Projektstand Beispiel", "Ziel neu"))
(V / "Projekte/Beratungshaus Muster/Vortrag Datenkultur/Gespräche/2026-12-10 – Abstimmung Vortrag.md").write_text("# Abstimmung Vortrag\n\n- Beginn um 10 Uhr\n", encoding="utf-8")
# Platzhalter-KI erweitern: schreibt bestellte Dateien, liefert Leserberichte, ändert oder scheitert auf Stichwort, merkt sich jeden Auftrag
ki = W / "bin/claude"; s = ki.read_text(encoding="utf-8")
if "FELDTEST" not in s:
    extra = r'''
# FELDTEST
with open(%r, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(auftrag, ensure_ascii=False) + "\n")
if "<<<LESER" in auftrag:
    R = re.findall("(?m)^- ([^:\n]+): ", auftrag.split("aus Sicht dieser Leserrollen")[1].split("Nenne je Rolle")[0])
    print("Insgesamt verständlich, aber ohne klare Empfehlung.\n<<<LESER " + json.dumps({"rollen": [{"rolle": r, "eindruck": "Eindruck von " + r, "funde": [{"nr": 2, "text": "Fund auf Folie 2 für " + r, "vorschlag": "Kosten nennen"}, {"nr": 0, "text": "Fund für die ganze Datei", "vorschlag": ""}]} for r in R]}, ensure_ascii=False) + " LESER>>>"); sys.exit(0)
if "TESTFEHLER" in auftrag.split("Bisheriger Verlauf")[0].split("Quellen")[0] or "TESTFEHLER" in auftrag.split("nach diesem Auftrag:")[-1]:
    print("Absturz im Test", file=sys.stderr); sys.exit(1)
m = re.search("Ändere die bestehende Datei „([^“]+)“", auftrag)
if m and "TESTUNVERÄNDERT" not in auftrag:
    f = m.group(1)
    if f.endswith(".pptx"):
        from pptx import Presentation
        p = Presentation(f); p.slides[0].shapes.title.text = p.slides[0].shapes.title.text + " (KI)"; p.save(f)
    elif f.endswith(".docx"):
        from docx import Document
        d = Document(f); d.add_paragraph("Ergänzt durch die KI."); d.save(f)
    else:
        open(f, "a", encoding="utf-8").write("\nErgänzt durch die KI.\n")
    print("GEÄNDERT: Text angepasst."); sys.exit(0)
m = re.search("(?:Speichere unter `|speichere sie genau unter „)([^`“]+)", auftrag)
if m:
    import os
    os.makedirs(os.path.dirname(m.group(1)), exist_ok=True)
    if m.group(1).endswith(".pptx"):
        from pptx import Presentation
        p = Presentation(); x = p.slides.add_slide(p.slide_layouts[1]); x.shapes.title.text = "Neu"; p.save(m.group(1))
    else:
        from docx import Document
        d = Document(); d.add_heading("Neu", 1); d.save(m.group(1))
    print("Fertig."); sys.exit(0)
if "Beantworte eine Frage zur Datei" in auftrag:
    print("**Antwort** der KI: Die Datei nennt <zehn> Quellen & fünf Termine."); sys.exit(0)
''' % str(W / "ki-auftraege.jsonl")
    ki.write_text(s.replace("time.sleep(1.5)\n", "time.sleep(1.5)\n" + extra, 1), encoding="utf-8")
print("bereit")
