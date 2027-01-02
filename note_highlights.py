"""The latest notes about a project in a few lines, for the card „Aus den letzten Notizen“ on the overview of a project.

Read from the notes each time, nothing is stored and no AI is used: every line is a line of the note itself, shortened at the end at most.
Sections of the daily notes, conversations and free notes count alike. Lines about what was decided, what is still open, a risk or a date come first.
Tasks stay out, they stand under „Braucht dich“."""
import re
import unicodedata

import cockpit as c

SHORT, SHORT_LINES = 140, 2        # a section on the page of a client
NOTES, LINES, LENGTH, READ = 3, 2, 220, 12        # notes on the card, lines of each, characters of a line, files opened at most
SKIP = re.compile(r"^(?:transkript|aufnahme|unklar\b|einordnung|aufgaben|diktat\b)", re.I)          # sections that hold no result
TRANSCRIPT = re.compile(r"transkript|transcript", re.I)
# The first match gives a line its mark, so what is still open comes before what was decided („noch nicht entschieden“)
MARKS = (("open", 3, re.compile(r"\b(?:offen(?:e[rns]?)? (?:ist|sind|bleib\w*|frage\w*|punkt\w*)|(?:ist|sind|bleibt|bleiben) (?:noch )?offen|ungeklärt|unklar|noch nicht (?:entschieden|geklärt|klar|beschlossen)|noch zu klären)\b|\?$", re.I)),
         ("decision", 4, re.compile(r"\b(?:entschieden|entscheidung(?::| ist| gefallen)|beschlossen|beschluss|vereinbart|geeinigt|einigung|freigegeben|genehmigt|zugestimmt|abgelehnt|beauftragt)\b", re.I)),
         ("risk", 3, re.compile(r"\b(?:risik(?:o|en)|gefährdet|verzöger\w*|verzug|blockiert|engpass|kritisch)\b", re.I)),
         ("date", 2, re.compile(r"\b(?:frist|deadline|stichtag|abgabe)\b|\bbis (?:zum |ende |anfang |mitte |spätestens )?(?:\d{1,2}\.\s?\d{1,2}\.|\d{1,2}\. ?[A-ZÄ]|(?:mon|diens|donners|frei|sams|sonn)tag|mittwoch|januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)", re.I)))
HEADS = ((re.compile(r"^(?:entscheid|beschl|vereinbar|ergebnis)", re.I), "decision", 4), (re.compile(r"^(?:offen|fragen)", re.I), "open", 3), (re.compile(r"^risik", re.I), "risk", 3),
         (re.compile(r"^(?:kernpunkt|zusammenfassung|fazit|wichtig|nächste schritte)", re.I), "", 2))
ASIDE = re.compile(r"^(?:[-*+]\s+)?\**(?:⚠|Teilnehmende|Teilnehmer|Dabei\b)", re.I)          # remarks of the writer and lists of people say nothing about the result


def lines_of(raw, wanted=None, most=LINES, length=LENGTH):
    """The telling lines of a text in their order: [{"text", "mark"}], at most `most` of them. wanted: only lines that match it."""
    found, skip, head, code = [], False, ("", 1), False
    for i, line in enumerate(raw):
        s = line.strip()
        if s.startswith("```"):
            code = not code
            continue
        if s.startswith("#"):
            title = c.clean_md(s.lstrip("# ")).strip()
            if s.startswith(("# ", "## ")) or not skip:
                skip = bool(SKIP.match(title))
            head = next(((m, n) for rx, m, n in HEADS if rx.match(title)), ("", 1))
            continue
        if code or skip or not s or s.startswith(("|", "<!--", "---", ">", "![", "→")) or re.match(r"^[-*+]\s+\[.\]", s) or "In work/place eintragen:" in s or re.match(r"^(?:[-*+]\s+)?(?:Projekt|Datum|Kunde|Teilnehmende|Personen):\s", s):
            continue
        if wanted and not wanted.search(s):
            continue
        text = c.clean_md(re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", s)).strip()
        if len(text) < 12 or text.endswith(":"):
            continue
        mark, weight = next(((m, n) for m, n, rx in MARKS if rx.search(text)), ("", 0))
        found.append((max(weight, head[1]), i, {"text": text if len(text) <= length else text[:length].rsplit(" ", 1)[0] + " …", "mark": mark or head[0]}))
    best = sorted(found, key=lambda x: (-x[0], x[1]))[:most]
    return [x[2] for x in sorted(best, key=lambda x: x[1])]


def of_client(s, org, rx):
    """The one or two lines of a section that matter for a client. A section the client only occurs in gives the lines that name it."""
    raw = [unicodedata.normalize("NFC", x) for x in s["text"] if not ASIDE.match(x)]
    if org not in s["contact"]:
        found = lines_of(raw, rx, SHORT_LINES, SHORT) if rx else []
        if found or any(x != org for x in s["clients"]):
            return [x["text"] for x in found]
    return [x["text"] for x in lines_of(raw, None, SHORT_LINES, SHORT)]


def collect(vault, sections, notes, today, wanted=None):
    """sections: parts of the daily notes as {"date", "rel", "title", "lines", "own"}. notes: rows of workplace.notes_of and related_notes.
    A section that belongs to something else only adds the lines that name this project (wanted)."""
    days = {}
    for s in sections:          # the same heading twice on one day is one entry
        k = (s["rel"], s["title"], s["own"])
        days[k] = dict(s, kind="tag", lines=days[k]["lines"] + s["lines"]) if k in days else dict(s, kind="tag")
    rows = list(days.values()) + \
           [{"date": n["date"], "rel": n["rel"], "title": n["title"], "kind": "gespraech" if n["kind"] == "gespraech" else "projekt"} for n in notes if n["kind"] != "prep" and not TRANSCRIPT.search(n["title"])]
    out, seen, opened = [], set(), 0
    for r in sorted((r for r in rows if r["date"] and r["date"] <= today), key=lambda r: (r["date"], r["kind"] == "gespraech"), reverse=True):      # on the same day the conversation says more than the line about it
        if "lines" not in r:
            opened += 1
            if opened > READ:
                continue
        raw = r["lines"] if "lines" in r else c.frontmatter(c.read(vault / r["rel"]))[1].split("\n")
        L = [x for x in lines_of(raw, None if r.get("own", True) else wanted) if x["text"].casefold() not in seen]
        if not L or not r.get("own", True) and not wanted:
            continue
        seen |= {x["text"].casefold() for x in L}
        out.append({"date": r["date"], "rel": r["rel"], "title": r["title"], "kind": r["kind"], "lines": L})
        if len(out) == NOTES:
            break
    return out
