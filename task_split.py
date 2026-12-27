"""One line, one task (from 2.5.2): finds lines that hold several tasks, suggests the parts and writes them as separate lines.

Suggestions are only a start: the window on „Heute“ shows them, the person edits and confirms. Nothing is split on its own.
RULE goes to the AI with every job that writes tasks, also when a job has its own version in the data folder.
"""
import re

import cockpit as c
import neu
import quellen
import workplace

RULE = """

## Eine Aufgabe je Zeile (gilt immer, auch wenn oben etwas anderes steht)
- Jede Zeile mit Kästchen `- [ ]` enthält genau eine Aufgabe, die sich für sich allein abhaken lässt. Nennt die Quelle mehrere Dinge, etwa ein Papier, eine Strategie und eine E-Mail, schreib je Sache eine eigene Zeile, jede mit derselben Frist, Person und Quelle.
- Der Text der Aufgabe ist kurz: Gegenstand und Tätigkeit, höchstens zwölf Wörter. Herkunft, Begründung und Anmerkungen gehören nicht hinein."""
RULE_COMMITMENTS = """
- In `Zusagen.md` steht eine nötige Anmerkung in einem eigenen Feld direkt nach dem Text: `… · Hinweis: <Anmerkung> · bis TT.MM. · seit TT.MM. · [[Quelle]]`.
- Enthält ein offener Eintrag in `Zusagen.md` mehrere Aufgaben, teile ihn jetzt in einzelne Zeilen auf. Person, Frist, „seit“ und Quelle bleiben in jeder Zeile gleich. Es geht dabei keine Aufgabe verloren, auch nicht wegen der Obergrenze."""
JOBS = {"morgenbriefing", "diktat", "sprachnotizen", "eingang"}

HINT = re.compile(r"\s*·\s*Hinweis:\s*(.+?)(?=\s+·\s|\s*$)")
FIELDS = re.compile(r"\s*·\s*(?:Hinweis:|(?:bis|fällig|seit)\s+\d|\[\[)")
MARK = re.compile(r"\s*(?:(?:⏳|📅|✅|🛫|➕)\s*\d{4}-\d{2}-\d{2}|🆔\s*[A-Za-z0-9_-]+|🔁\s*[^⏳📅🛫➕🆔#⏫🔼🔽🔺⏬]+|[⏫🔼🔽🔺⏬]|(?<!\S)#zusage\s+(?:an|von)\s+\[\[[^\]]+\]\]|(?<!\S)#[^\s#]+)")
TAIL = re.compile(r"\s*\(([^()]{40,})\)\s*$")
VERB = re.compile(r"[a-zäöüß]+(?:en|ern|eln)$")
LINK_WORD = re.compile(r"^(?:und\s+)?(?:danach|dazu|außerdem|anschließend|ebenso|sowie|dann)\s+", re.I)
CLAUSE = re.compile(r"^(?:und\s+)?(?:um|dass|damit|weil|wenn|falls|ob|wie|was|bevor|bis|sobald|der|die|das|den|dem|vor allem|insbesondere|jetzt|also|zum Beispiel|z\. ?B\.)\s", re.I)
MAX = 12


def title_note(text):
    """Text of a task without a long remark in brackets at its end, and that remark."""
    text = str(text or "").strip()
    m = HINT.search(text)
    if m:
        return (text[:m.start()] + text[m.end():]).strip(), m.group(1).strip()
    m = TAIL.search(text)
    return (text[:m.start()].strip(), m.group(1).strip()) if m and m.start() > 5 else (text, "")


def _top(text, sep):
    """Splits at sep, but not inside brackets."""
    out, depth, last = [], 0, 0
    for m in re.finditer(r"[(\[]|[)\]]|" + sep, text):
        if m.group(0) in "([":
            depth += 1
        elif m.group(0) in ")]":
            depth = max(0, depth - 1)
        elif not depth:
            out.append(text[last:m.start()])
            last = m.end()
    return [x.strip() for x in out + [text[last:]] if x.strip()]


def _is_task(s):
    """Something with a noun and a verb at its end: „Folien schicken“."""
    s = re.sub(r"\s*\([^()]*\)\s*$", "", s).strip(" .")
    w = s.split()
    return len(w) > 1 and bool(VERB.fullmatch(w[-1])) and any(x[:1].isupper() for x in w[:-1])


def _cap(s):
    return s[:1].upper() + s[1:]


def _pieces(title):
    out = []
    for block in _top(title, r";\s+"):
        got = []
        for x in _top(block, r",\s+|\s+und\s+(?:danach|dann|anschließend)\s+"):
            body = LINK_WORD.sub("", x)
            if got and (CLAUSE.match(x) or not _is_task(body) or not _is_task(got[-1])):
                got[-1] += ", " + x
            else:
                got.append(body if got else x)
        if out and not _is_task(got[0]):      # what follows a semicolon is a remark unless it reads like a task
            out[-1] += "; " + ", ".join(got)
        else:
            out += got
    return [_cap(x) for x in out]


def suggest(text):
    """Parts of a line and the remark that is left. One part: nothing to split."""
    title, note = title_note(text)
    parts, rest = _pieces(title), []
    for block in _top(note, r";\s+") if note else []:
        keep = []
        for x in _top(block, r",\s+"):
            m = re.match(r"(?:und\s+)?(?:dazu|außerdem|sowie)\s+(.+)$", x)
            more = [y for y in re.split(r"\s+(?:und|sowie)\s+", m.group(1))] if m else []
            if more and all(re.match(r"(?:(?:die|der|das|den|eine|einen|ein)\s+)?[A-ZÄÖÜ]", y) for y in more):
                parts += [_cap(y) for y in more]
            else:
                keep.append(x)
        if keep:
            rest.append(", ".join(keep))
    return parts[:MAX], "; ".join(rest)


def view(text):
    """What the interface needs next to the unchanged text."""
    title, note = title_note(text)
    n = len(suggest(text)[0])
    return {"title": title, "note": note, "tasks": n if n > 1 else 0}


def _read(raw):
    """Line → (head, text with links, everything that belongs to each part, kind)"""
    m = c.ZUSAGE_RE.match(raw)
    if m:
        at = m.start(4)
        f = FIELDS.search(raw, at)
        end = f.start() if f else len(raw)
        text, tail = raw[at:end], raw[end:]
        h = HINT.search(tail)
        if h:
            text, tail = text + h.group(0), tail[:h.start()] + tail[h.end():]
        return raw[:at], text.strip(), tail, "commitment"
    m = c.TASK_RE.match(raw)
    if not m:
        raise c.Conflict("Diese Zeile ist keine Aufgabe.")
    body = m.group(4)
    marks = "".join(" " + x.group(0).strip() for x in MARK.finditer(body))
    return m.group(1) + m.group(2) + m.group(3), re.sub(r"\s{2,}", " ", MARK.sub(" ", body)).strip(), marks, "task"


def parts(raw):
    text = c.clean_md(_read(str(raw or ""))[1])
    p, note = suggest(text)
    return {"parts": p, "note": note}


def split(vault, cfg, rel, line, raw, texts, note=""):
    """Replaces one line by one line per task. Person, dates, tags and source stay in each of them; the number stays with the first."""
    clean = lambda s: re.sub(r"\s+", " ", str(s or "")).strip()
    texts, note = [clean(x) for x in texts if clean(x)], clean(note)
    if len(texts) < 2:
        raise c.Conflict("Bitte mindestens zwei Aufgaben eintragen.")
    if len(texts) > MAX or any(len(x) > 600 for x in texts + [note]):
        raise c.Conflict("Höchstens %d Aufgaben mit je 600 Zeichen." % MAX)
    raw = str(raw or "").rstrip("\r")
    head, body, tail, kind = _read(raw)
    if not re.match(r"^\s*[-*]\s+\[ \]", head):
        raise c.Conflict("Die Aufgabe ist schon erledigt.")
    tid = c.TID_RE.search(tail)
    rest = re.sub(r"\s*🆔\s*[A-Za-z0-9_-]+", "", tail)
    ids = ([tid.group(1)] if tid else []) + (workplace.task_ids(vault, [(rel, x) for x in texts[1:]]) if tid else [])
    rows = []
    for i, x in enumerate(texts):
        x = workplace._text_mit_verweisen(body, x)
        if note and not i:
            n = workplace._text_mit_verweisen(body, note)
            x += " · Hinweis: " + n.replace(" · ", ", ") if kind == "commitment" else " (" + n + ")"
        rows.append(head + x + rest + (" 🆔 " + ids[i] if ids else ""))

    def fn(lines):
        i = neu._find(lines, int(line or 0), raw)
        if i is None:
            raise c.Conflict("Die Aufgabe wurde inzwischen geändert. Bitte neu laden.")
        depth = lambda l: len(re.match(r"\s*", l.expandtabs(4)).group(0))
        end = i + 1
        while end < len(lines) and lines[end].strip() and depth(lines[end]) > depth(lines[i]):      # sub-tasks and remarks stay with the first task
            end += 1
        return lines[:i] + rows[:1] + lines[i + 1:end] + rows[1:] + lines[end:]
    return dict(quellen._edit(vault, cfg, rel, "Aufgabe aufgeteilt", fn), rows=rows)


def edit_commitment(vault, cfg, rel, line, raw, text=None, due=None):
    """Changes wording or date of a line in Zusagen.md. Person, remark, „seit“ and source stay as they are."""
    head, body, tail, _ = _read(raw)
    if text is not None:
        text = re.sub(r"\s+", " ", str(text)).strip()
        if len(text) < 2:
            raise c.Conflict("Bitte einen Text eintragen")
        h = HINT.search(body)
        body = workplace._text_mit_verweisen(body, text) + (h.group(0) if h and "Hinweis:" not in text else "")
    if due is not None:
        if due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
            raise c.Conflict("Datum bitte als JJJJ-MM-TT")
        tail = re.sub(r"\s*·\s*(?:bis|fällig)\s+\d{1,2}\.\d{1,2}\.(?:\d{2,4})?", "", tail)
        tail = (" · bis %s.%s.%s" % (due[8:], due[5:7], due[:4]) if due else "") + tail

    def fn(lines):
        i = neu._find(lines, int(line or 0), raw)
        if i is None:
            raise c.Conflict("Die Zusage wurde inzwischen geändert. Bitte neu laden.")
        lines[i] = head + body + tail
        return lines
    return quellen._edit(vault, cfg, rel, "Zusage geändert", fn)
