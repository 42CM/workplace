"""Writes the blocks of offer.py as a Word file (from 2.1.17), without any extra package and without the AI, so amounts stay exact.

With a Word template (.dotx, .docx) the file takes over its styles, header, footer and page size, the text of the template is left out.
Without one it gets a plain layout. The template itself is only read.
"""
import os
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
ROOT = '<w:document xmlns:w="%s" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">' % W
PAGE = '<w:sectPr><w:footerReference w:type="default" r:id="rId2"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1418" w:right="1304" w:bottom="1304" w:left="1418" w:header="709" w:footer="600" w:gutter="0"/></w:sectPr>'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
SIZES = {"title": 40, "subtitle": 26, "h1": 28, "h2": 23, "small": 18}     # half points, only where the template has no style
STYLE_NAMES = {"title": "title", "subtitle": "subtitle", "h1": "heading 1", "h2": "heading 2"}
DOC_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"

STYLES = HEAD + '<w:styles xmlns:w="%s"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="de-DE"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="271" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>' % W + "".join(
    '<w:style w:type="paragraph" w:styleId="%s"><w:name w:val="%s"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="%d" w:after="%d"/>%s</w:pPr><w:rPr>%s<w:color w:val="%s"/><w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr></w:style>'
    % (i, n, before, after, '<w:outlineLvl w:val="%d"/>' % lvl if lvl is not None else "", "<w:b/>" if bold else "", color, size, size) for i, n, before, after, lvl, bold, color, size in (
        ("Title", "Title", 480, 40, None, True, "0F1B33", 40), ("Subtitle", "Subtitle", 0, 240, None, False, "4D5B76", 26),
        ("Heading1", "heading 1", 360, 100, 0, True, "0F1B33", 28), ("Heading2", "heading 2", 240, 60, 1, True, "0F1B33", 23))) + "</w:styles>"
FOOTER = HEAD + '<w:ftr xmlns:w="%s"><w:p><w:pPr><w:jc w:val="right"/></w:pPr>%s</w:p></w:ftr>' % (W, "".join('<w:r><w:rPr><w:color w:val="4D5B76"/><w:sz w:val="18"/></w:rPr>%s</w:r>' % x for x in (
    '<w:t xml:space="preserve">Seite </w:t>', '<w:fldChar w:fldCharType="begin"/>', '<w:instrText xml:space="preserve"> PAGE </w:instrText>', '<w:fldChar w:fldCharType="separate"/>', "<w:t>1</w:t>", '<w:fldChar w:fldCharType="end"/>')))
PLAIN = {
    "[Content_Types].xml": HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="%s"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>' % DOC_TYPE,
    "_rels/.rels": HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
    "word/_rels/document.xml.rels": HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/></Relationships>',
    "word/styles.xml": STYLES, "word/footer1.xml": FOOTER}


class TemplateError(Exception):
    """The template cannot be used. The text is meant for people."""


def _run(text, bold=False, size=0, color=""):
    # characters XML does not allow (some come in with pasted or dictated text) would make the file unreadable
    lines = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(text)).split("\n")
    fmt = ("<w:b/>" if bold else "") + ('<w:color w:val="%s"/>' % color if color else "") + ('<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (size, size) if size else "")
    return "<w:r>%s%s</w:r>" % ("<w:rPr>%s</w:rPr>" % fmt if fmt else "", "<w:br/>".join('<w:t xml:space="preserve">%s</w:t>' % escape(x) for x in lines))


def _par(runs, style="", fmt=""):
    fmt = ('<w:pStyle w:val="%s"/>' % style if style else "") + fmt
    return "<w:p>%s%s</w:p>" % ("<w:pPr>%s</w:pPr>" % fmt if fmt else "", runs)


def _grid(rows, widths, line=(), head=False, right=()):
    """rows: [[xml of the runs]], line: numbers of the rows with a line above."""
    edge = lambda side, on: '<w:%s w:val="%s" w:sz="6" w:space="0" w:color="8A97AD"/>' % (side, "single" if on else "nil")
    X = ['<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="120" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>%s</w:tblGrid>' % (
        sum(widths), "".join('<w:gridCol w:w="%d"/>' % w for w in widths))]
    for n, row in enumerate(rows):
        X.append("<w:tr><w:trPr><w:cantSplit/>%s</w:trPr>" % ("<w:tblHeader/>" if head and not n else ""))
        for i, w in enumerate(widths):
            fmt = '<w:spacing w:before="50" w:after="50" w:line="240" w:lineRule="auto"/>' + ('<w:jc w:val="right"/>' if i in right else "")
            X.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:tcBorders>%s</w:tcBorders></w:tcPr>%s</w:tc>' % (w, edge("top", n in line), _par(row[i], "", fmt)))
        X.append("</w:tr>")
    return "".join(X) + "</w:tbl>"


def _body(B, styles, width):
    X = []
    for b in B:
        k = b[0]
        if k in STYLE_NAMES:
            s = styles.get(STYLE_NAMES[k], "")
            # numbered headings of a template would count next to the numbers of the packages
            X.append(_par(_run(b[1], not s and k != "subtitle", 0 if s else SIZES[k]), s, ("<w:keepNext/>" + '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr>') if k != "subtitle" else ""))
        elif k in ("p", "small"):
            X.append(_par(_run(b[1], size=SIZES["small"] if k == "small" else 0)))
        elif k == "gap":
            X.append(_par(_run("[offen: %s]" % b[1], True, color="8F4100")))
        elif k == "facts":
            w = int(width * .28)
            X += [_grid([[_run(a, True), _run(t)] for a, t in b[1]], [w, width - w]), _par("", "", '<w:spacing w:after="60"/>')]
        elif k == "two":
            w = int(width * .55)
            X += [_grid([[_run("\n".join(b[1])), _run("\n".join(b[2]))]], [w, width - w]), _par("")]
        elif k == "table":
            head, rows, foot, right = b[1:]
            n = len(head)
            small = 1700 if n < 4 else 1250 if n == 4 else 1480
            W_ = [small] * n
            W_[0 if 0 not in right else 1] = width - small * (n - 1)
            if n == 4:              # date, service, person, days
                W_ = [small, width - 2 * small - 2300, 2300, small]
            last = len(rows) - foot
            X += [_grid([[_run(x, True) for x in head]] + [[_run(x, i >= last) for x in r] for i, r in enumerate(rows)], W_, set(range(1, last + 2)) if foot else set(range(1, len(rows) + 1)), True, right), _par("")]
        elif k == "sign":
            w = width // 2
            X += [_par("", "", '<w:keepNext/><w:spacing w:before="900"/>'), _grid([[_run(b[1], size=SIZES["small"]), _run(b[2], size=SIZES["small"])]], [w, width - w], {0})]
    return "".join(X) + _par("")


def _from_template(path):
    """(parts of the template, start tag of the document, page settings, {style name: id}, text width)"""
    try:
        with zipfile.ZipFile(path) as z:
            parts = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
        doc = parts["word/document.xml"].decode("utf-8")
        types = parts["[Content_Types].xml"].decode("utf-8")
    except (OSError, zipfile.BadZipFile, KeyError, UnicodeDecodeError):
        raise TemplateError("Die Vorlage „%s“ lässt sich nicht lesen. Bitte eine andere wählen oder „Schlichtes Layout“ nehmen." % Path(path).name)
    start = re.search(r"<w:document\b[^>]*>", doc)
    if not start or "macroEnabled" in types:
        raise TemplateError("Die Vorlage „%s“ hat ein Format, das work/place nicht übernehmen kann. Bitte als .dotx oder .docx speichern." % Path(path).name)
    # the settings of the last section stand directly before the end of the text
    sect = re.findall(r"<w:sectPr\b(?:(?!<w:sectPr\b).)*?</w:sectPr>", doc, re.S)
    sect = sect[-1] if sect else '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1418" w:right="1304" w:bottom="1304" w:left="1418" w:header="709" w:footer="600" w:gutter="0"/></w:sectPr>'
    at = lambda tag, a, d: int((re.search(r'<w:%s\b[^>]*\bw:%s="(\d+)"' % (tag, a), sect) or [0, d])[1])
    width = max(4000, at("pgSz", "w", 11906) - at("pgMar", "left", 1418) - at("pgMar", "right", 1304))
    styles = {}
    for s in re.findall(r"<w:style\b[^>]*>.*?</w:style>", parts.get("word/styles.xml", b"").decode("utf-8", "replace"), re.S):
        i, n = re.search(r'w:styleId="([^"]+)"', s), re.search(r'<w:name w:val="([^"]+)"', s)
        if i and n and 'w:type="paragraph"' in s:
            styles[n[1].lower()] = i[1]
    parts["[Content_Types].xml"] = re.sub(r"application/vnd\.openxmlformats-officedocument\.wordprocessingml\.template\.main\+xml", DOC_TYPE, types).encode("utf-8")
    for x in [x for x in parts if x.startswith("word/comments") or x == "docProps/thumbnail.jpeg"]:       # belongs to the text that is left out
        name = "/" + x
        parts["[Content_Types].xml"] = re.sub(r'<Override\b[^>]*PartName="%s"[^>]*/>' % re.escape(name), "", parts["[Content_Types].xml"].decode("utf-8")).encode("utf-8")
        for r in ("word/_rels/document.xml.rels", "_rels/.rels"):
            if r in parts:
                parts[r] = re.sub(r'<Relationship\b[^>]*Target="/?(?:word/)?%s"[^>]*/>' % re.escape(x.split("/", 1)[1] if x.startswith("word/") else x), "", parts[r].decode("utf-8")).encode("utf-8")
        parts.pop(x)
    return parts, doc[:start.end()], sect, styles, width


def build(B, template=None):
    """The Word file as {part name: content}."""
    if template:
        parts, start, sect, styles, width = _from_template(template)
    else:
        parts, start, sect, width = dict(PLAIN), HEAD + ROOT, PAGE, 11906 - 1418 - 1304
        styles = {"title": "Title", "subtitle": "Subtitle", "heading 1": "Heading1", "heading 2": "Heading2"}
    parts["word/document.xml"] = start + "<w:body>" + _body(B, styles, width) + sect + "</w:body></w:document>"
    return parts


def write(path, B, template=None):
    """Create the file. An existing file is never replaced."""
    parts, path = build(B, template), Path(path)
    if path.exists():
        raise FileExistsError(str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("~" + path.name + ".teil")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for name in sorted(parts, key=lambda n: n != "[Content_Types].xml"):
                z.writestr(name, parts[name])
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
