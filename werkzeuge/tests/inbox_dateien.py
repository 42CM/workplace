"""Legt echte Dateien verschiedener Art in den Inbox Upload eines Teststands. Alle Inhalte sind erfunden.

    python werkzeuge/tests/inbox_dateien.py <ordner Inbox Upload>
"""
import struct
import sys
import zipfile
from email.message import EmailMessage
from pathlib import Path

SICHER = {"Bericht.pdf": "Förderantrag", "Konzept.docx": "Strategie 2030", "Folien.pptx": "Datenplattform", "Zahlen.xlsx": "Digitale Bürgerdienste", "Notiz.md": "Förderantrag",
          "Mail.eml": "Strategie 2030", "Outlook-Mail.msg": "Datenplattform"}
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


def eml(p: Path, subject, body, html=False, charset="utf-8", files=()):
    """Mail, deren Text base64-kodiert ist wie bei vielen Mailprogrammen: im Rohtext steht kein lesbares Wort."""
    m = EmailMessage()
    m["Subject"], m["From"], m["To"], m["Date"] = subject, "Erika Musterfrau <erika@example.org>", "Alex Beispiel <alex@example.org>", "Mon, 07 Dec 2026 09:30:00 +0100"
    m.set_content(body, subtype="html" if html else "plain", charset=charset, cte="base64")
    for name in files:
        m.add_attachment(b"%PDF-1.4", maintype="application", subtype="pdf", filename=name)
    p.write_bytes(m.as_bytes())


def ole(p: Path, streams):
    """Kleinste gültige OLE-Datei, der Behälter von Outlook-Mails. streams: {"Strom" oder "Ordner/Strom": Bytes}."""
    FREE, END, NONE = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFF
    entries = [{"name": "Root Entry", "kind": 5, "kids": [], "data": b""}]
    folders = {"": 0}
    for path, data in streams.items():
        folder, _, name = path.rpartition("/")
        if folder not in folders:
            folders[folder] = len(entries)
            entries[0]["kids"].append(len(entries))
            entries.append({"name": folder, "kind": 1, "kids": [], "data": b""})
        entries[folders[folder]]["kids"].append(len(entries))
        entries.append({"name": name, "kind": 2, "kids": [], "data": data})
    sectors, fat, mini, minifat = [], [], b"", []

    def put(data):
        """Bytes in 512er-Blöcke legen und verketten, zurück kommt der erste Block."""
        first, n = len(sectors), (len(data) + 511) // 512
        for i in range(n):
            sectors.append(data[i * 512:(i + 1) * 512].ljust(512, b"\0"))
            fat.append(first + i + 1 if i < n - 1 else END)
        return first if n else END

    for e in entries[1:]:
        d = e["data"]
        if len(d) >= 4096:
            e["start"] = put(d)
        elif d:                                             # kurze Ströme liegen in 64er-Blöcken im Strom des Hauptordners
            e["start"], n = len(minifat), (len(d) + 63) // 64
            minifat += [len(minifat) + i + 1 for i in range(n - 1)] + [END]
            mini += d.ljust(n * 64, b"\0")
    entries[0]["data"], entries[0]["start"] = mini, put(mini)
    table = put(struct.pack("<%dI" % len(minifat), *minifat).ljust((len(minifat) * 4 + 511) // 512 * 512, b"\xff"))
    right = {a: b for e in entries for a, b in zip(e["kids"], e["kids"][1:])}
    raw = b""
    for i, e in enumerate(entries):
        name = (e["name"] + "\0").encode("utf-16-le")
        raw += name.ljust(64, b"\0") + struct.pack("<HBBIII", len(name), e["kind"], 1, NONE, right.get(i, NONE), e["kids"][0] if e["kids"] else NONE)
        raw += b"\0" * 36 + struct.pack("<IQ", e.get("start", 0), len(e["data"]))
    empty = b"\0" * 64 + struct.pack("<HBBIII", 0, 0, 0, NONE, NONE, NONE) + b"\0" * 48
    raw += empty * (-len(entries) % 4)
    directory = put(raw)
    here = len(sectors)                                     # eine Tabelle reicht für 128 Blöcke, mehr braucht kein Testfall
    fat.append(0xFFFFFFFD)
    assert len(fat) <= 128
    sectors.append(struct.pack("<128I", *(fat + [FREE] * (128 - len(fat)))))
    head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack("<HHHHH6xIIIIIIIIII", 0x3E, 3, 0xFFFE, 9, 6, 0, 1, directory, 0, 4096, table if minifat else END, len(minifat) and (len(minifat) + 127) // 128, END, 0, here)
    p.write_bytes(head.ljust(512, b"\xff") + b"".join(sectors))


def msg(p: Path, subject, body="", html=b"", codepage=0, files=(), sent=134100270000000000, kind="IPM.Note"):
    """Outlook-Mail. codepage=0: Texte in Unicode, sonst in diesem Zeichensatz wie bei älteren Mails."""
    enc, art = ("cp%d" % codepage, "001E") if codepage else ("utf-16-le", "001F")
    fixed = struct.pack("<HHIQ", 0x40, 0x0039, 6, sent) + (struct.pack("<HHIII", 3, 0x3FFD, 6, codepage, 0) if codepage else b"") + struct.pack("<HHIII", 3, 0x3FDE, 6, 65001, 0)
    texts = {0x001A: kind, 0x0037: subject, 0x0C1A: "Erika Musterfrau", 0x5D01: "erika@example.org", 0x0E04: "Beispiel, Alex; Team Beispiel", 0x1000: body}
    s = {"__substg1.0_%04X%s" % (n, art): t.encode(enc) for n, t in texts.items() if t}
    s["__properties_version1.0"] = b"\0" * 32 + fixed
    if html:
        s["__substg1.0_10130102"] = html
    for i, name in enumerate(files):
        s["__attach_version1.0_#%08X/__substg1.0_3707%s" % (i, art)] = name.encode(enc)
        s["__attach_version1.0_#%08X/__substg1.0_37010102" % i] = b"%PDF-1.4" * 700
    ole(p, s)


def anlegen(up: Path, ordner=True):
    up.mkdir(parents=True, exist_ok=True)
    pdf(up / "Bericht.pdf", ["Zwischenbericht zum Projekt Förderantrag", "Frist für die Abgabe ist der 31. Januar."])
    pdf(up / "Artikel.pdf", ["Beispielzeitung, Seite 12", "Vom Treppenlauf und anderen Wettbewerben, ohne Bezug zu einem Vorhaben."])
    docx(up / "Konzept.docx", ["Konzept", "Entwurf für das Vorhaben Strategie 2030 mit drei Bausteinen."])
    pptx(up / "Folien.pptx", [("Stand", "Die Datenplattform geht im März in den Probebetrieb.")])
    pptx(up / "Vorlage.pptx", [("Workshop", "Allgemeine Vorlage für Workshops")])
    xlsx(up / "Zahlen.xlsx", [["Digitale Bürgerdienste", "Kosten"], ["Betrieb", "12000"]])
    (up / "Notiz.md").write_text("# Gedanke\n\nNächster Schritt im Förderantrag klären.\n", encoding="utf-8")
    eml(up / "Mail.eml", "Rückmeldung", "Guten Tag,\n\ndie Bausteine für das Vorhaben Strategie 2030 sind abgestimmt.\n")
    msg(up / "Outlook-Mail.msg", "Nächste Schritte", "Die Datenplattform braucht bis März eine Schnittstelle.", files=("Schnittstelle.pdf",))
    if ordner:
        (up / "Unterlagen Lenkung").mkdir(exist_ok=True)
        (up / "Unterlagen Lenkung" / "Tagesordnung.txt").write_text("Tagesordnung Lenkungskreis Digitalisierung\n", encoding="utf-8")
        (up / "_to_delete").mkdir(exist_ok=True)
        (up / "_to_delete" / "alt.txt").write_text("bleibt unberührt\n", encoding="utf-8")


if __name__ == "__main__":
    anlegen(Path(sys.argv[1]))
