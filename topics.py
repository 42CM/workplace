"""Arbeitsfelder, Region mit Umkreis und Nachrichtensuche je Feld (Quellen.md › Suchbegriffe, ab 2.1.12).

Der Themenkatalog liegt in web/fields.json, Orte und Postleitzahlen in web/places.json. Beides nutzt auch die Oberfläche.
In der Notiz steht nur, was du gewählt hast, lesbar und von Hand änderbar:

    ### Region
    - **Hannover + 50 km:** PLZ 30159 + 50 km
    - **Hessen:** Bundesland Hessen
    - **Deutschland:** deutschlandweit
    - **Mein Gebiet:** Wort, Wort            (wie bisher: einfache Wortliste)

    ### Suche
    - **Kita und frühe Bildung:** Region     (oder: überall)
"""
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

WEB = Path(__file__).resolve().parent / "web"
PLACEHOLDER = re.compile(r"^(deine region|bundesland|größere städte)$", re.I)
WORD = re.compile(r"[\wäöüßÄÖÜ]+(?:[-./][\wäöüßÄÖÜ]+)*")
# Nach diesen Wörtern ist „Essen“ oder „Leer“ ein Ort
BEFORE_PLACE = {"in", "aus", "bei", "nach", "um", "stadt", "kreis", "landkreis", "gemeinde", "region", "raum", "kreisstadt", "samtgemeinde", "großraum"}
MAX_TERMS, MAX_PLACES = 8, 6          # Google liest höchstens 32 Wörter je Suche


@lru_cache(maxsize=1)
def catalog():
    return json.loads((WEB / "fields.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def places():
    d = json.loads((WEB / "places.json").read_text(encoding="utf-8"))
    d["by_plz"] = {p[0]: p for p in d["plz"]}
    return d


def distance(a, b, c, d):
    x = math.radians(d - b) * math.cos(math.radians((a + c) / 2))
    return 6371 * math.hypot(x, math.radians(c - a))


def parse_area(term):
    """Liest eine Angabe unter ### Region: ('plz', nummer, km), ('state', name), ('all',) oder None für ein gewöhnliches Wort."""
    t = term.strip()
    m = re.fullmatch(r"(?:PLZ\s*)?(\d{5})\s*\+\s*(\d{1,3})\s*km", t, re.I)
    if m:
        return "plz", m.group(1), int(m.group(2))
    m = re.fullmatch(r"Bundesland\s+(\S.*)", t, re.I)
    if m:
        name = next((s for s in places()["states"] if s.lower() == m.group(1).strip().lower()), None)
        return ("state", name) if name else None
    return ("all",) if re.fullmatch(r"deutschlandweit|bundesweit", t, re.I) else None


@lru_cache(maxsize=64)
def _towns(area):
    """Orte eines Gebiets, die größten zuerst."""
    d = places()
    if area[0] == "state":
        i = d["states"].index(area[1])
        return [t for t in d["towns"] if t[1] == i]
    p = d["by_plz"].get(area[1])
    if not p:
        return []
    got = [t for t in d["towns"] if distance(p[2], p[3], t[2], t[3]) <= area[2]]
    return got or [[p[1], 0, p[2], p[3], 0]]


class Region:
    """Alle Einträge unter ### Region zusammen. search(text) sagt, ob ein Ort oder Begriff der Region vorkommt."""

    def __init__(self, entries, word_rx, loose=False):
        self.everywhere, self.areas, words, names = False, [], [], []
        for e in entries:
            plain = []
            for t in e["terms"]:
                a = parse_area(t)
                if a and a[0] == "all":
                    self.everywhere = True
                elif a:
                    self.areas.append(a)
                elif not PLACEHOLDER.match(t):
                    plain.append(t)
            if plain or any(parse_area(t) for t in e["terms"] if parse_area(t) != ("all",)):
                names.append(e["name"])
            if plain and loose and not PLACEHOLDER.match(e["name"]):
                plain = [e["name"]] + plain
            words += plain
        self.words = list(dict.fromkeys(words))
        # Ein Gebiet: sein Name. Mehrere: ein kurzer gemeinsamer Name für den Filter-Knopf.
        names = [n for n in names if not PLACEHOLDER.match(n)]
        self.name = names[0] if len(names) == 1 else "Meine Region" if names else ""
        rx = [word_rx(w) for w in self.words]
        self._rx = rx
        self._states = [re.compile(r"(?<![\w-])" + re.escape(a[1]) + r"(?!\w*-)", re.I) for a in self.areas if a[0] == "state"]
        amb = set(catalog().get("ambiguous") or [])
        self._sure, self._unsure = set(), set()
        for a in self.areas:
            for t in _towns(a):
                (self._unsure if t[0] in amb or (len(t[0]) <= 4 and t[4] < 5000) else self._sure).add(t[0])
        self._unsure -= self._sure
        self._long = max([len(n.split()) for n in self._sure | self._unsure] or [0])

    def __bool__(self):
        return bool(self.words or self.areas)

    def _place(self, text):
        if not self._long:
            return False
        ws = WORD.findall(text)
        for i in range(len(ws)):
            for n in range(1, self._long + 1):
                if i + n > len(ws):
                    break
                w = " ".join(ws[i:i + n])
                for v in ([w, w[:-1]] if w.endswith("s") else [w]) + (w.split("-") if n == 1 and "-" in w else []):
                    if v in self._sure:
                        return True
                    if v in self._unsure and i and ws[i - 1].lower() in BEFORE_PLACE:
                        return True
        return False

    def search(self, text):
        return any(r.search(text) for r in self._rx) or any(r.search(text) for r in self._states) or self._place(text)

    def largest(self, n=MAX_PLACES):
        """Die wichtigsten Orte für eine Suche: reihum aus jedem Gebiet, damit kein Gebiet fehlt."""
        rows = [[w] for w in self.words[:n]] if not self.areas else [self.words[:n]] if self.words else []
        rows += [([a[1]] if a[0] == "state" else []) + [t[0] for t in _towns(a)[:n]] for a in self.areas]
        out = []
        for i in range(n):
            for r in rows:
                if i < len(r) and r[i] not in out:
                    out.append(r[i])
        return out[:n]


def topic_key(field, topic):
    """Name eines Katalogthemas in der Notiz. Kommt er in mehreren Feldern vor, steht das Feld dahinter."""
    n = sum(1 for f in catalog()["fields"] for t in f["topics"] if t["name"] == topic)
    return topic if n == 1 else "%s (%s)" % (topic, field)


def quoted(term):
    """Ein Suchbegriff für Google News: „A + B“ heißt beides, Wortgruppen stehen in Anführungszeichen."""
    parts = [p.strip().strip('"') for p in re.split(r"\s\+\s", term) if p.strip()]
    q = ['"%s"' % p if " " in p else p for p in parts]
    return q[0] if len(q) == 1 else "(%s)" % " ".join(q)


def google_url(q):
    return "https://news.google.com/rss/search?q=%s&hl=de&gl=DE&ceid=DE:de" % quote_plus(q)


def search_sources(terms, region):
    """Nachrichtensuchen, die unter ### Suche eingeschaltet sind. Ohne Eintrag dort geht nichts an Google."""
    mine = {t["name"].lower(): t["terms"] for t in terms["themen"]}
    out = []
    for s in terms.get("suche") or []:
        field = next((f for f in catalog()["fields"] if f["name"].lower() == s["name"].lower()), None)
        lists = [mine.get(topic_key(field["name"], t["name"]).lower()) or [] for t in field["topics"]] if field else [mine.get(s["name"].lower()) or []]
        words = []
        for i in range(max([len(x) for x in lists] or [0])):      # reihum, damit jedes Thema vorkommt
            words += [x[i] for x in lists if i < len(x) and x[i] not in words]
        words = words[:MAX_TERMS]
        if not words:
            continue
        near = "".join(s["terms"]).strip().lower() == "region" and not region.everywhere
        where = region.largest() if near else []
        q = " OR ".join(quoted(w) for w in words)
        if where:
            q = "(%s) (%s)" % (q, " OR ".join(quoted(w) for w in where))
        out.append({"name": "Google News: " + s["name"] + (" · " + region.name if where else ""), "art": "rss", "bezug": s["name"],
                    "section": "Nachrichtensuche", "status": "", "regional": bool(where), "url": google_url(q)})
    return out
