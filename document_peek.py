"""
A short look into a document: what it calls itself, and its first sentences. Reads only, writes and stores nothing.

Many files carry a name that only the sender understands (numbers and initials). The time travel shows the heading of the first
page instead. The file keeps its name. What was read stays in memory until the file changes or the app is closed.
"""
import re
from pathlib import Path

import office

MAX_BYTES = 60_000_000
_seen = {}              # path → (state of the file, result)
_WORD = re.compile(r"[^\W\d_]{4,}")
_EMPTY = re.compile(r"^(scan|scans|img|image|foto|photo|bild|dokument|document|doc|datei|file|unbenannt|untitled|download|neu|new|kopie|copy|print|druck|seite|page|anhang|attachment|unterschrieben|signed|docusign|version|final|entwurf|draft|pdf)\d*$", re.I)
# Lines on a first page that are no heading: numbers of a sending service, addresses, page numbers, dates
_NOISE = re.compile(r"envelope|docusign|@|https?:|www\.|^\W*(seite|page)\b|^\W*\d[\d\s./:-]*$|\b\d{5}\b\s+\S|(straße|strasse|str\.)\s*\d|^(tel|fax|telefon|iban|von|an|datum|betreff|to|from|date)\b", re.I)
_KIND = re.compile(r"vertrag|vereinbarung|angebot|rechnung|bericht|konzept|strategie|protokoll|gutachten|antrag|bescheid|leitfaden|handbuch|contract|agreement|offer|invoice|report|proposal|concept|strategy|minutes", re.I)


def cryptic(name):
    """True if a file name tells nobody what is inside: no real word, or only a few letters between numbers."""
    t = re.sub(r"\d{4}-\d{2}-\d{2}", " ", re.sub(r"[_\-–.]+", " ", str(name)))
    words = [w for w in _WORD.findall(t) if not _EMPTY.match(w) and re.search(r"[aeiouyäöü]", w, re.I)]
    if not words:
        # „Vita“ and „AGB 2026“ are short but clear, a long number is not
        return bool(re.search(r"\d{4,}", re.sub(r"\b(19|20)\d\d\b", " ", t))) or not re.search(r"[^\W\d_]{3,}", " ".join(w for w in t.split() if not _EMPTY.match(w)))
    return len(re.findall(r"\d", t)) > 2 * sum(map(len, words))


def _clean(t):
    return re.sub(r"\s+", " ", str(t or "").replace("\ufffe", "").replace("\x02", "")).strip(" \t•·▪|_–-:")


def _good(t):
    return bool(3 < len(t) <= 160 and re.search(r"[^\W\d_]{4,}", t) and not _NOISE.search(t))


def _pdf(p):
    """(lines of the first page as [height, text], number of pages)"""
    import pypdfium2 as pdfium
    with office._pdfium:
        doc = pdfium.PdfDocument(str(p))
        try:
            n = len(doc)
            if not n:
                return [], 0
            page = doc[0]
            tp = page.get_textpage()
            rows = []           # [left, bottom, right, top]
            for i in range(min(tp.count_rects(), 400)):
                a, b, d, e = tp.get_rect(i)
                z = rows[-1] if rows else None
                if z and min(e, z[3]) - max(b, z[1]) > .5 * min(e - b, z[3] - z[1]):
                    rows[-1] = [min(a, z[0]), min(b, z[1]), max(d, z[2]), max(e, z[3])]
                else:
                    rows.append([a, b, d, e])
            out = [[r[3] - r[1], _clean(tp.get_text_bounded(r[0] - 1, r[1] - 1, r[2] + 1, r[3] + 1)), r[1]] for r in rows]
            tp.close()
            page.close()
            return [r for r in out if r[1]], n
        finally:
            doc.close()


def _pdf_title(rows):
    """The heading stands out by its size. Among the large lines the one that names the kind of the paper wins („Rahmenvertrag“)."""
    if not rows:
        return "", 0
    sizes = sorted((r[0], len(r[1])) for r in rows)         # the size most of the text is set in
    half, usual = sum(n for _, n in sizes) / 2, 0
    for usual, n in sizes:
        half -= n
        if half <= 0:
            break
    big = [i for i, r in enumerate(rows[:40]) if r[0] > usual * 1.22 and _good(r[1])]
    if not big:
        big = [i for i, r in enumerate(rows[:12]) if _good(r[1]) and _KIND.search(r[1]) and len(r[1]) < 70]
        return (rows[big[0]][1], big[0] + 1) if big else ("", 0)
    i = next((k for k in big if _KIND.search(rows[k][1])), max(big, key=lambda k: rows[k][0]))
    title, j = rows[i][1], i + 1
    while j < len(rows) and len(title) < 90 and abs(rows[j][0] - rows[i][0]) < .15 * rows[i][0] and rows[j - 1][2] - rows[j][2] < 2.2 * rows[i][0] and _good(rows[j][1]):       # a heading over several lines
        title, j = title + " " + rows[j][1], j + 1
    return title, j


def _lead(parts, title):
    """The first real sentences, without headings, addresses and numbers."""
    out = ""
    for t in map(_clean, parts):
        if len(t) < 25 or t == title or _NOISE.search(t) or not re.search(r"[a-zäöü]{3,}.*\s.*[a-zäöü]{3,}", t):
            if len(out) > 60:
                break
            continue
        out = (out + " " + t).strip()
        if len(out) > 240:
            break
    return out if len(out) <= 240 else out[:240].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"


def _read(p):
    ext, title, parts, pages = p.suffix.lower(), "", [], 0
    if ext == ".pdf":
        rows, pages = _pdf(p)
        title, at = _pdf_title(rows)
        parts = [r[1] for r in rows[at:]]
    elif ext in (".docx", ".pptx"):
        L = office.outline(p, 1200)
        if ext == ".pptx":
            pages = len(L)
        for o in L[:8]:
            if not title and _good(_clean(o["titel"])):
                title = _clean(o["titel"])
            parts += ([] if o["kopf"] else [o["titel"]]) + o["text"].split("\n")
    return {"title": title[:110].rsplit(" ", 1)[0] + " …" if len(title) > 110 else title, "lead": _lead(parts, title), "pages": pages}


def known(p: Path):
    """What was read before, or None."""
    hit = _seen.get(str(p))
    try:
        s = p.stat()
    except OSError:
        return None
    return hit[1] if hit and hit[0] == (s.st_mtime_ns, s.st_size) else None


def peek(p: Path):
    """{title, lead, pages} of a document. Empty texts if nothing can be read, for example in a scan."""
    old = known(p)
    if old:
        return old
    res = {"title": "", "lead": "", "pages": 0}
    try:
        s = p.stat()
        if s.st_size <= MAX_BYTES:
            res = _read(p)
    except Exception:           # damaged or locked file: the time travel then names the folder
        try:
            s = p.stat()
        except OSError:
            return res
    while len(_seen) > 2000:
        _seen.pop(next(iter(_seen)), None)
    _seen[str(p)] = ((s.st_mtime_ns, s.st_size), res)
    return res
