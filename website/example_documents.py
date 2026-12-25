"""Gestaltete Beispiel-Dokumente für die Website-Bilder: eine Präsentation und die Angebotsvorlage der erfundenen Firma.

deck(ziel, sprache)          Projektstand der Muster Logistik GmbH, sechs Folien mit Bildern, Diagrammen und Zeitplan
offer_template(ziel)         Word-Vorlage „Beratungshaus Muster“ mit Logo, Briefkopf und Fußzeile. Den Inhalt schreibt work/place selbst (offer.py)

Firmen, Adressen und Zahlen sind erfunden. Die Bilder in website/beispiel zeichnet example_scenes.js.
"""
import io
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

SCENES = Path(__file__).resolve().parent / "beispiel"
NAVY, BLUE, TEAL, AMBER, CORAL, INK, GREY, PALE, WHITE = "0F2447", "2F6FED", "12A594", "FFB020", "FF6B4A", "1B2A41", "5B6B84", "F2F6FC", "FFFFFF"
FONT, HEAD = "Inter", "Inter Display"

TEXT = {
    "de": {"title": "Projektstand\nDatenplattform", "for": "Vorlage für den Vorstand\nNovember 2026", "org": "Muster Logistik GmbH", "foot": "Projektstand Datenplattform",
           "goal": ("Ziel", "Ein Datenstand für alle Standorte", [("Ein Katalog", "Alle Abteilungen nutzen dasselbe Verzeichnis."), ("Eine Freigabe", "Der Vorstand bestätigt die Struktur."), ("Ein Pilot", "Start mit zwei Standorten im ersten Quartal.")]),
           "state": ("Stand", "Zwei Drittel der Abteilungen sind geprüft", [("6", "Abteilungen im Workshop"), ("42", "Datenquellen beschrieben"), ("4 von 6", "Abteilungen geprüft")], "Fortschritt je Arbeitspaket", ["Quellen erfassen", "Datenmodell", "Schnittstelle", "Dashboard"]),
           "sources": ("Datenquellen", "42 Quellen fließen in einen Katalog", [("Vertrieb und Kundendienst", 19), ("Lager und Versand", 14), ("Einkauf", 9)], "Quellen je Bereich"),
           "open": ("Offene Punkte", "Drei Entscheidungen stehen aus", [("Stammdaten", "Zuständigkeit für die Pflege klären", "Vorstand"), ("Zugriffsrechte", "Rechte je Abteilung festlegen", "Leitung IT"), ("Budget", "Mittel für die Pilotphase bestätigen", "Controlling")], "Entscheidung bei"),
           "next": ("Nächste Schritte", "Der Weg bis zum Pilot", [("18.12.", "Liste der Datenquellen"), ("20.12.", "Vorlage für den Vorstand"), ("21.12.", "Meeting Digitalisierung"), ("22.01.", "Schnittstelle im Test"), ("26.02.", "Pilot an zwei Standorten")])},
    "en": {"title": "Project status\nData platform", "for": "Paper for the board\nNovember 2026", "org": "Muster Logistik GmbH", "foot": "Project status data platform",
           "goal": ("Goal", "One set of data for all sites", [("One catalogue", "All departments use the same directory."), ("One approval", "The board confirms the structure."), ("One pilot", "Start with two sites in the first quarter.")]),
           "state": ("Status", "Two thirds of the departments are checked", [("6", "departments in the workshop"), ("42", "data sources described"), ("4 of 6", "departments checked")], "Progress per work package", ["Record sources", "Data model", "Interface", "Dashboard"]),
           "sources": ("Data sources", "42 sources feed one catalogue", [("Sales and service", 19), ("Warehouse and shipping", 14), ("Purchasing", 9)], "Sources per area"),
           "open": ("Open points", "Three decisions are pending", [("Master data", "Clarify who maintains it", "Board"), ("Access rights", "Define rights per department", "Head of IT"), ("Budget", "Confirm funds for the pilot", "Controlling")], "Decision by"),
           "next": ("Next steps", "The way to the pilot", [("18 Dec", "List of data sources"), ("20 Dec", "Paper for the board"), ("21 Dec", "Meeting on digital topics"), ("22 Jan", "Interface in testing"), ("26 Feb", "Pilot at two sites")])},
}
PROGRESS = (100, 80, 35, 10)


def deck(target, lang="de"):
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
    from pptx.enum.shapes import MSO_SHAPE as S
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Inches, Pt
    t, rgb = TEXT[lang], RGBColor.from_string
    pr = Presentation()
    pr.slide_width, pr.slide_height = Inches(13.333), Inches(7.5)

    def shape(s, kind, x, y, w, h, fill, line=None, round_=None):
        q = s.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
        q.fill.solid()
        q.fill.fore_color.rgb = rgb(fill)
        q.shadow.inherit = False
        if line:
            q.line.color.rgb, q.line.width = rgb(line), Pt(1)
        else:
            q.line.fill.background()
        if round_ is not None:
            q.adjustments[0] = round_
        return q

    def write(tf, text, size, color=INK, bold=False, font=FONT, align=None, anchor=None, space=1.0):
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        if anchor:
            tf.vertical_anchor = anchor
        for i, line in enumerate(text.split("\n")):
            p = tf.paragraphs[0] if not i else tf.add_paragraph()
            p.line_spacing = space
            if align:
                p.alignment = align
            r = p.add_run()
            r.text, r.font.size, r.font.bold, r.font.name, r.font.color.rgb = line, Pt(size), bold, font, rgb(color)

    def text(s, x, y, w, h, *a, **k):
        q = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        write(q.text_frame, *a, **k)
        return q

    def picture(s, name, x, y, w, h):
        """Bild auf das Feld zuschneiden, ohne es zu verzerren."""
        q = s.shapes.add_picture(str(SCENES / (name + ".jpg")), Inches(x), Inches(y))
        have, want = q.width / q.height, w / h
        cut = (1 - want / have) / 2 if have > want else (1 - have / want) / 2
        if have > want:
            q.crop_left = q.crop_right = cut
        else:
            q.crop_top = q.crop_bottom = cut
        q.left, q.top, q.width, q.height = Inches(x), Inches(y), Inches(w), Inches(h)
        return q

    def rounded(q, share):
        q.auto_shape_type = S.ROUNDED_RECTANGLE
        q._element.spPr.prstGeom.get_or_add_avLst()._add_gd().set("name", "adj")
        q._element.spPr.prstGeom.avLst[0].set("fmla", "val %d" % (share * 100000))

    def mark(s, x, y, k=1.0, light=False):
        """Logo der Muster Logistik GmbH: drei versetzte Pakete und der Name."""
        for dx, dy, c in ((0, .2, BLUE), (.2, 0, TEAL), (.4, .2, AMBER)):
            shape(s, S.DIAMOND, x + dx * k, y + dy * k, .4 * k, .4 * k, c)
        text(s, x + .95 * k, y + .05 * k, 4, .5 * k, t["org"], 14 * k, WHITE if light else NAVY, True, HEAD, anchor=MSO_ANCHOR.MIDDLE)

    def slide(key, n, dark=False):
        s = pr.slides.add_slide(pr.slide_layouts[5])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(NAVY if dark else WHITE)
        h = s.shapes.title
        h.left, h.top, h.width, h.height = Inches(.8), Inches(1.0), Inches(11.6), Inches(.8)
        write(h.text_frame, t[key][1], 34, WHITE if dark else NAVY, True, HEAD, PP_ALIGN.LEFT, MSO_ANCHOR.TOP)
        text(s, .8, .62, 6, .35, t[key][0].upper(), 13, "5FE0D0" if dark else TEAL, True)
        mark(s, .8, 6.82, .62, dark)
        text(s, 8.5, 6.86, 4.03, .3, "%s   |   %d" % (t["foot"], n), 10.5, "9DB2D6" if dark else GREY, align=PP_ALIGN.RIGHT)
        return s

    # 1 Titel
    s = pr.slides.add_slide(pr.slide_layouts[5])
    picture(s, "hall", 0, 0, 13.333, 7.5)
    shape(s, S.RECTANGLE, 0, 0, 5.35, 7.5, NAVY)
    shape(s, S.RECTANGLE, 5.35, 0, .09, 7.5, TEAL)
    h = s.shapes.title
    h.left, h.top, h.width, h.height = Inches(.8), Inches(2.35), Inches(4.4), Inches(1.7)
    write(h.text_frame, t["title"], 38, WHITE, True, HEAD, PP_ALIGN.LEFT, MSO_ANCHOR.TOP, .95)
    s.shapes._spTree.append(h._element)         # über das Bild legen
    shape(s, S.RECTANGLE, .8, 4.3, .9, .07, AMBER)
    text(s, .8, 4.6, 4.2, .8, t["for"], 16, "C9D6EE")
    mark(s, .8, .75, 1, True)

    # 2 Ziel
    s = slide("goal", 2)
    rounded(picture(s, "sites", 7.0, 1.95, 5.53, 4.55), .04)
    for i, (a, b) in enumerate(t["goal"][2]):
        y, c = 1.95 + i * 1.56, (BLUE, TEAL, AMBER)[i]
        shape(s, S.ROUNDED_RECTANGLE, .8, y, 5.9, 1.43, PALE, round_=.1)
        shape(s, S.OVAL, 1.08, y + .36, .7, .7, c)
        text(s, 1.08, y + .36, .7, .7, str(i + 1), 20, WHITE, True, HEAD, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
        text(s, 2.05, y + .28, 4.4, .4, a, 19, NAVY, True, HEAD)
        text(s, 2.05, y + .72, 4.4, .6, b, 14, GREY)

    # 3 Stand
    s = slide("state", 3)
    for i, (a, b) in enumerate(t["state"][2]):
        c = (BLUE, TEAL, NAVY)[i]
        shape(s, S.ROUNDED_RECTANGLE, .8 + i * 3.97, 2.0, 3.8, 1.75, c, round_=.08)
        text(s, 1.1 + i * 3.97, 2.18, 3.3, .9, a, 46, WHITE, True, HEAD)
        text(s, 1.1 + i * 3.97, 3.13, 3.3, .4, b, 14.5, "E6EEFC")
    text(s, .8, 4.08, 6, .4, t["state"][3], 16, NAVY, True, HEAD)
    for i, (a, n) in enumerate(zip(t["state"][4], PROGRESS)):
        y = 4.62 + i * .5
        text(s, .8, y, 2.4, .3, a, 14, INK, anchor=MSO_ANCHOR.MIDDLE)
        shape(s, S.ROUNDED_RECTANGLE, 3.3, y + .03, 8.2, .24, "E3EAF6", round_=.5)
        shape(s, S.ROUNDED_RECTANGLE, 3.3, y + .03, 8.2 * n / 100, .24, (TEAL, TEAL, BLUE, AMBER)[i], round_=.5)
        text(s, 11.65, y, .9, .3, "%d %%" % n if lang == "de" else "%d%%" % n, 14, NAVY, True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

    # 4 Datenquellen
    s = slide("sources", 4, True)
    rounded(picture(s, "core", .8, 1.95, 6.35, 4.6), .04)
    text(s, 7.6, 1.95, 4.9, .4, t["sources"][3], 16, WHITE, True, HEAD)
    d = CategoryChartData()
    d.categories = [a for a, _ in t["sources"][2]]
    d.add_series(t["sources"][3], [n for _, n in t["sources"][2]])
    ch = s.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(8.3), Inches(2.3), Inches(3.1), Inches(2.75), d).chart
    ch.has_legend, ch.has_title = False, False
    for i, c in enumerate((CORAL, TEAL, AMBER)):
        f = ch.plots[0].series[0].points[i].format
        f.fill.solid()
        f.fill.fore_color.rgb, f.line.color.rgb = rgb(c), rgb(NAVY)
    text(s, 9.1, 3.2, 1.5, .8, "42", 38, WHITE, True, HEAD, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    for i, (a, n) in enumerate(t["sources"][2]):
        y = 5.14 + i * .47
        shape(s, S.OVAL, 7.6, y + .07, .2, .2, (CORAL, TEAL, AMBER)[i])
        text(s, 7.95, y, 3.9, .34, a, 15, "DCE6F8", anchor=MSO_ANCHOR.MIDDLE)
        text(s, 11.6, y, .93, .34, str(n), 18, WHITE, True, HEAD, PP_ALIGN.RIGHT, MSO_ANCHOR.MIDDLE)

    # 5 Offene Punkte
    s = slide("open", 5)
    for i, (a, b, who) in enumerate(t["open"][2]):
        x, c = .8 + i * 3.97, (CORAL, AMBER, BLUE)[i]
        shape(s, S.ROUNDED_RECTANGLE, x, 2.0, 3.8, 4.4, PALE, round_=.04)
        shape(s, S.RECTANGLE, x + .3, 2.0, 1.1, .1, c)
        q = shape(s, S.OVAL, x + .3, 2.45, 1.0, 1.0, c)
        if i == 0:                              # Datenbank, Schlüssel und Diagramm aus einfachen Formen
            shape(s, S.CAN, x + .59, 2.68, .42, .54, WHITE)
        elif i == 1:
            shape(s, S.DONUT, x + .53, 2.76, .36, .36, WHITE)
            shape(s, S.RECTANGLE, x + .87, 2.9, .26, .08, WHITE)
            shape(s, S.RECTANGLE, x + 1.05, 2.94, .07, .14, WHITE)
        else:
            for k, b_ in enumerate((.2, .33, .48)):
                shape(s, S.RECTANGLE, x + .57 + k * .17, 3.2 - b_, .12, b_, WHITE)
        text(s, x + .3, 3.7, 3.2, .45, a, 21, NAVY, True, HEAD)
        text(s, x + .3, 4.2, 3.2, .9, b, 15, INK, space=1.1)
        text(s, x + .3, 5.45, 3.2, .3, t["open"][3], 11.5, GREY)
        text(s, x + .3, 5.72, 3.2, .4, who, 15, NAVY, True)

    # 6 Nächste Schritte
    s = slide("next", 6)
    rounded(picture(s, "route", .8, 1.95, 11.73, 2.45), .07)
    shape(s, S.RECTANGLE, 1.6, 4.93, 10.1, .06, "C9D6EC")
    shape(s, S.RECTANGLE, 1.6, 4.93, 1.26, .06, TEAL)
    for i, (a, b) in enumerate(t["next"][2]):
        x = 1.6 + i * 2.52
        shape(s, S.OVAL, x - .19, 4.77, .38, .38, TEAL if not i else WHITE, BLUE if i else None)
        text(s, x - 1.1, 5.32, 2.2, .4, a, 18, NAVY, True, HEAD, PP_ALIGN.CENTER)
        text(s, x - 1.1, 5.72, 2.2, .7, b, 13, GREY, align=PP_ALIGN.CENTER)
    pr.save(str(target))


def logo(px=640):
    """Zeichen der erfundenen Beratungshaus Muster GmbH: ein Haus aus drei Bögen."""
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d, u = ImageDraw.Draw(im), px / 64
    d.rounded_rectangle([0, 0, px - 1, px - 1], 15 * u, fill="#" + NAVY)
    d.polygon([(32 * u, 11 * u), (54 * u, 29 * u), (10 * u, 29 * u)], fill="#" + AMBER)
    for x, c in ((12, WHITE), (26.5, "5FE0D0"), (41, WHITE)):
        d.pieslice([x * u, 33 * u, (x + 11) * u, 44 * u], 180, 360, fill="#" + c)
        d.rectangle([x * u, 38.4 * u, (x + 11) * u, 53 * u], fill="#" + c)
    return im.resize((px // 2, px // 2), Image.LANCZOS)


def offer_template(target):
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    rgb, d = RGBColor.from_string, Document()

    def border(el, side, color, size):
        b = OxmlElement("w:pBdr")
        x = OxmlElement("w:" + side)
        for k, v in (("val", "single"), ("sz", str(size)), ("space", "6"), ("color", color)):
            x.set(qn("w:" + k), v)
        b.append(x)
        el.paragraph_format.element.get_or_add_pPr().append(b)

    def style(name, font, size, color, bold, before, after, line=1.0):
        s = d.styles[name]
        s.font.name, s.font.size, s.font.bold, s.font.italic, s.font.color.rgb = font, Pt(size), bold, False, rgb(color)
        f = s.element.get_or_add_rPr().get_or_add_rFonts()
        for k in list(f.attrib):
            if "Theme" in k:
                del f.attrib[k]
        for k in ("ascii", "hAnsi", "cs", "eastAsia"):
            f.set(qn("w:" + k), font)
        s.paragraph_format.space_before, s.paragraph_format.space_after, s.paragraph_format.line_spacing = Pt(before), Pt(after), line
        for b in s.element.findall(".//" + qn("w:pBdr")):
            b.getparent().remove(b)
        return s

    style("Normal", FONT, 9.5, INK, False, 0, 6, 1.2)
    style("Title", HEAD, 30, NAVY, True, 16, 0)
    style("Subtitle", HEAD, 15, TEAL, True, 0, 8)
    border(style("Heading 1", HEAD, 14, NAVY, True, 16, 6), "bottom", TEAL, 8)
    style("Heading 2", HEAD, 11, BLUE, True, 9, 3)
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Cm(2.3), Cm(2.0), Cm(2.6), Cm(2.9)
    sec.header_distance, sec.footer_distance = Cm(1.0), Cm(.9)
    sec.different_first_page_header_footer = True

    def runs(p, parts, align=None):
        p.paragraph_format.space_after, p.paragraph_format.line_spacing = Pt(0), 1.15
        if align is not None:
            p.alignment = align
        for text, size, color, bold in parts:
            r = p.add_run(text)
            r.font.size, r.font.color.rgb, r.font.bold = Pt(size), rgb(color), bold

    def table(part, widths, rows=1):
        t = part.add_table(rows, len(widths), Cm(sum(widths)))
        t.alignment, t.autofit = WD_TABLE_ALIGNMENT.LEFT, False
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
            for c in t.columns[i].cells:
                c.width = Cm(w)
        return t

    png = io.BytesIO()
    logo().save(png, "PNG")
    # Briefkopf der ersten Seite
    h = sec.first_page_header
    c = table(h, [2.3, 7.9, 6.5]).rows[0].cells
    c[0].paragraphs[0].add_run().add_picture(png, Cm(1.6))
    runs(c[1].paragraphs[0], [("Beratungshaus Muster", 17, NAVY, True)])
    runs(c[1].add_paragraph(), [("Strategie, Daten, Einführung", 9.5, TEAL, True)])
    for i, x in enumerate(("Beratungshaus Muster GmbH", "Musterallee 12", "12345 Musterstadt", "kontakt@example.org")):
        runs(c[2].paragraphs[0] if not i else c[2].add_paragraph(), [(x, 8.5, NAVY if not i else GREY, not i)], WD_ALIGN_PARAGRAPH.RIGHT)
    p = h.add_paragraph()
    runs(p, [(" ", 4, GREY, False)])
    border(p, "bottom", AMBER, 18)
    runs(h.add_paragraph(), [(" ", 13, GREY, False)])
    e = h.paragraphs[0]
    if not e.text and e is not p:
        e._element.getparent().remove(e._element)
    # Folgeseiten: kleine Kopfzeile
    p = sec.header.paragraphs[0]
    png.seek(0)
    p.add_run().add_picture(png, Cm(.55))
    runs(p, [("  Beratungshaus Muster", 9.5, NAVY, True), ("\t\tAngebot", 9, GREY, False)])
    border(p, "bottom", AMBER, 8)
    # Fußzeile auf allen Seiten
    for f in (sec.first_page_footer, sec.footer):
        p = f.paragraphs[0]
        runs(p, [(" ", 3, GREY, False)])
        border(p, "bottom", "C9D6EC", 6)
        c = table(f, [5.6, 5.6, 5.5]).rows[0].cells
        for q, (a, L) in zip(c, (("Beratungshaus Muster GmbH", ("Musterallee 12, 12345 Musterstadt", "Geschäftsführung: Alex Beispiel")), ("Kontakt", ("kontakt@example.org", "www.example.org")),
                                 ("Register und Bank", ("Amtsgericht Musterstadt, HRB 00000", "Musterbank, IBAN DE00 MUSTER")))):
            runs(q.paragraphs[0], [(a, 7.5, NAVY, True)])
            for x in L:
                runs(q.add_paragraph(), [(x, 7.5, GREY, False)])
        runs(f.add_paragraph(), [(" ", 1, GREY, False)])
    raw = io.BytesIO()
    d.save(raw)
    with zipfile.ZipFile(raw) as a, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:       # als Vorlage kennzeichnen (.dotx)
        for i in a.infolist():
            b = a.read(i)
            if i.filename == "[Content_Types].xml":
                b = b.replace(b"wordprocessingml.document.main+xml", b"wordprocessingml.template.main+xml")
            z.writestr(i.filename, b)
