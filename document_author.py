"""
Who saved a document last, and when. Word, Excel and PowerPoint (also LibreOffice) write both into the file itself. Unlike the date
of the file this stays the same when somebody copies, downloads or syncs it. Reads only, stores nothing.
"""
import datetime as dt
import html
import re
import zipfile
from pathlib import Path

OFFICE = {"docx", "pptx", "xlsx"}
OPEN = {"odt", "odp", "ods"}
MAX_BYTES = 2_000_000       # of the small part with the facts
CLOUD_ONLY = 0x400000       # Windows: the content lies in the cloud, reading would download it
_seen = {}                  # path → (state of the file, result)
_WORD = re.compile(r"[^\W\d_]+")


def _field(text, tag):
    m = re.search(r"<(?:\w+:)?%s(?:\s[^>]*)?>([^<]*)<" % tag, text)
    return html.unescape(m.group(1)).strip() if m else ""


def _day(stamp):
    """The local day of a time such as 2026-12-30T23:30:00Z, or ""."""
    try:
        t = dt.datetime.fromisoformat(re.sub(r"\.\d+", "", stamp).replace("Z", "+00:00"))
        return (t.astimezone() if t.tzinfo else t).date().isoformat()
    except (ValueError, OSError, OverflowError):
        return ""


def last_saved(p: Path):
    """(name, day) of the last save, ("", "") if the file does not say so."""
    ext, res = p.suffix.lower().lstrip("."), ("", "")
    if ext not in OFFICE | OPEN:
        return res
    try:
        s = p.stat()
        state = (s.st_mtime_ns, s.st_size)
        hit = _seen.get(str(p))
        if hit and hit[0] == state:
            return hit[1]
        if getattr(s, "st_file_attributes", 0) & CLOUD_ONLY:
            return res
        with zipfile.ZipFile(p) as z:
            part = "docProps/core.xml" if ext in OFFICE else "meta.xml"
            if z.getinfo(part).file_size <= MAX_BYTES:
                text = z.read(part).decode("utf-8", "replace")
                res = (_field(text, "lastModifiedBy"), _day(_field(text, "modified"))) if ext in OFFICE else (_field(text, "creator"), _day(_field(text, "date")))
    except PermissionError:     # open in Word right now: try again next time
        return res
    except Exception:           # damaged or protected: says nothing about its author
        res = ("", "")
        try:
            s = p.stat()
            state = (s.st_mtime_ns, s.st_size)
        except OSError:
            return res
    while len(_seen) > 5000:
        _seen.pop(next(iter(_seen)), None)
    _seen[str(p)] = (state, res)
    return res


def is_me(name, own):
    """True if a name in a document means one of the own names. „Alex Beispiel, Beispiel GmbH“ and „Beispiel, Alex“ count as „Alex Beispiel“.
    A single word such as „Alex“ has to stand alone, other people have that first name too."""
    words = [w.casefold() for w in _WORD.findall(str(name or ""))]
    for n in own:
        mine = [w.casefold() for w in _WORD.findall(str(n or ""))]
        if mine and (set(mine) <= set(words) if len(mine) > 1 else words == mine):
            return True
    return False
