"""Legt echte Dateien verschiedener Art in den Inbox Upload eines Teststands. Alle Inhalte sind erfunden.

    python werkzeuge/tests/inbox_dateien.py <ordner Inbox Upload>
"""
import sys
import zipfile
from pathlib import Path

SICHER = {"Bericht.pdf": "Förderantrag", "Konzept.docx": "Strategie 2030", "Folien.pptx": "Datenplattform", "Zahlen.xlsx": "Digitale Bürgerdienste", "Notiz.md": "Förderantrag"}
UNSICHER = ["Artikel.pdf", "Vorlage.pptx"]


def pdf(p: Path, zeilen):
    """Kleinste gültige PDF mit Textebene (zeilen) oder ohne Text (leer, wie eine eingescannte Seite)."""
    esc = lambda t: t.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    strom = b"BT /F1 12 Tf 60 780 Td 16 TL " + b" ".join(b"(" + esc(z) + b") Tj T*" for z in zeilen) + b" ET" if zeilen else b"0.5 g 80 400 400 200 re f"
    obj = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
           b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
           b"<</Length %d>>stream\n%s\nendstream" % (len(strom), strom), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    out, pos = b"%PDF-1.4\n", []
    for i, o in enumerate(obj, 1):
        pos.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (i, o)
    x = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % n for n in pos) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x
    p.write_bytes(out)


def docx(p: Path, zeilen):
    from docx import Document
    d = Document()
    for z in zeilen:
        d.add_paragraph(z)
    d.save(str(p))


def pptx(p: Path, folien):
    from pptx import Presentation
    pr = Presentation()
    for titel, text in folien:
        s = pr.slides.add_slide(pr.slide_layouts[1])
        s.shapes.title.text, s.placeholders[1].text = titel, text
    pr.save(str(p))


def xlsx(p: Path, zeilen):
    texte = [w for z in zeilen for w in z]
    with zipfile.ZipFile(p, "w") as z_:
        z_.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Übersicht" sheetId="1"/></sheets></workbook>')
        z_.writestr("xl/sharedStrings.xml", "<sst>" + "".join("<si><t>%s</t></si>" % t for t in texte) + "</sst>")
        n, r = 0, []
        for z in zeilen:
            r.append("<row>" + "".join('<c t="s"><v>%d</v></c>' % (n + i) for i in range(len(z))) + "</row>")
            n += len(z)
        z_.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData>" + "".join(r) + "</sheetData></worksheet>")


def anlegen(up: Path, ordner=True):
    up.mkdir(parents=True, exist_ok=True)
    pdf(up / "Bericht.pdf", ["Zwischenbericht zum Projekt Förderantrag", "Frist für die Abgabe ist der 31. Januar."])
    pdf(up / "Artikel.pdf", ["Beispielzeitung, Seite 12", "Vom Treppenlauf und anderen Wettbewerben, ohne Bezug zu einem Vorhaben."])
    docx(up / "Konzept.docx", ["Konzept", "Entwurf für das Vorhaben Strategie 2030 mit drei Bausteinen."])
    pptx(up / "Folien.pptx", [("Stand", "Die Datenplattform geht im März in den Probebetrieb.")])
    pptx(up / "Vorlage.pptx", [("Workshop", "Allgemeine Vorlage für Workshops")])
    xlsx(up / "Zahlen.xlsx", [["Digitale Bürgerdienste", "Kosten"], ["Betrieb", "12000"]])
    (up / "Notiz.md").write_text("# Gedanke\n\nNächster Schritt im Förderantrag klären.\n", encoding="utf-8")
    if ordner:
        (up / "Unterlagen Lenkung").mkdir(exist_ok=True)
        (up / "Unterlagen Lenkung" / "Tagesordnung.txt").write_text("Tagesordnung Lenkungskreis Digitalisierung\n", encoding="utf-8")
        (up / "_to_delete").mkdir(exist_ok=True)
        (up / "_to_delete" / "alt.txt").write_text("bleibt unberührt\n", encoding="utf-8")


if __name__ == "__main__":
    anlegen(Path(sys.argv[1]))
