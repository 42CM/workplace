"""One line, one task (from 2.5.2): finds lines that hold several tasks, suggests the parts and writes them as separate lines.

Suggestions are only a start: the window on „Heute“ shows them, the person edits and confirms. Nothing is split on its own.
RULE goes to the AI with every job that writes tasks, also when a job has its own version in the data folder.
"""
import re

import cockpit as c
import tasks
import tasks_note

RULE = """

## Eine Aufgabe je Zeile (gilt immer, auch wenn oben etwas anderes steht)
- Jede Zeile mit Kästchen `- [ ]` enthält genau eine Aufgabe, die sich für sich allein abhaken lässt. Nennt die Quelle mehrere Dinge, etwa ein Papier, eine Strategie und eine E-Mail, schreib je Sache eine eigene Zeile, jede mit derselben Frist, Person und Quelle.
- Der Text der Aufgabe ist kurz: Gegenstand und Tätigkeit, höchstens zwölf Wörter. Herkunft, Begründung und Anmerkungen gehören nicht hinein."""
RULE_STATE = """

## Vorhandene Aufgaben (gilt immer, auch wenn oben etwas anderes steht)
- Aufgaben mit einer Kennung wie `🆔 A-12` stehen in der Datenbank von work/place. Text, Kennung und Ort der Zeile änderst du nicht.
- Sagt die Quelle ausdrücklich, dass eine solche Aufgabe erledigt oder verschoben ist, ändere in ihrer Zeile nur den Haken oder das Datum. work/place zeigt dem Nutzer die Abweichung, und er bestätigt sie mit einem Klick."""
RULE_PROMISES = """

## Zusagen (gilt immer, auch wenn oben oder in CLAUDE.md etwas anderes steht)
- Zusagen sind Aufgaben in der Datenbank von work/place. `%(dir)s/Zusagen.md` ist nur eine Ausgabe davon: lies sie, ändere sie aber nie.
- Zusagen, die dort und in den Projektnotizen noch fehlen, schreibst du in das Tagesbriefing von heute unter `## Neue Zusagen`, je Zusage eine Zeile: `- [ ] #zusage an [[Vorname Nachname]] Was zugesagt wurde 📅 JJJJ-MM-TT`, wenn der Nutzer etwas zugesagt hat, und `- [ ] #zusage von [[Vorname Nachname]] …`, wenn er auf etwas wartet. Das Datum nur, wenn eine Frist bekannt ist. Ohne neue Zusagen entfällt der Abschnitt.
- Betrifft die Zusage ein Projekt, steht dessen Name als `[[Projekt]]` am Ende des Textes. work/place zeigt jede Zeile als Vorschlag, und erst wenn der Nutzer ihn annimmt, wird daraus eine Aufgabe mit Nummer. Ob etwas erledigt ist, entscheidet der Nutzer in work/place, du änderst keine Haken."""
JOBS = {"morgenbriefing", "diktat", "sprachnotizen", "eingang"}

HINT = re.compile(r"\s*·\s*Hinweis:\s*(.+?)(?=\s+·\s|\s*$)")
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


def parts(raw):
    p, note = suggest(tasks_note.words_of(str(raw or "")))
    return {"parts": p, "note": note}


def split(vault, cfg, k, tid, texts, note=""):
    """One task becomes several. The first keeps number and remark, the others get the same people, dates, project and place."""
    clean = lambda s: re.sub(r"\s+", " ", str(s or "")).strip()
    texts, note = [clean(x) for x in texts if clean(x)], clean(note)
    if len(texts) < 2:
        raise c.Conflict("Bitte mindestens zwei Aufgaben eintragen.")
    if len(texts) > MAX or any(len(x) > 400 for x in texts + [note]):
        raise c.Conflict("Höchstens %d Aufgaben mit je 400 Zeichen." % MAX)
    t = tasks.get(k, tid)
    if not t or t["geloescht"]:
        raise c.Conflict("Die Aufgabe wurde inzwischen geändert. Bitte neu laden.")
    if t["status"] not in tasks.OPEN:
        raise c.Conflict("Die Aufgabe ist schon erledigt.")
    new = []

    def run():
        folk = {r: [p["person_id"] for p in t["people"] if p["role"] == r] for r in tasks.ROLES}
        same = {f: t[f] for f in ("status", "projekt_id", "package_id", "strand_id", "parent_nr", "log_id", "frist", "geplant", "spalte", "priority", "pfad")}
        for x in texts[1:]:
            new.append(tasks.save(k, dict(same, text=x, people=folk)))
        tasks.save(k, {"text": texts[0] + (" (%s)" % note if note else "")}, tid)
    undo = tasks_note.recorded(vault, cfg, k, run)
    tasks_note.add_after(vault, cfg, k, tid, new)
    return {"tids": [tid] + new, "undo": undo}
