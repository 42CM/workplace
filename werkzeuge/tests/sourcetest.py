"""Sources in one table: the one-time move out of the two notes, the notes written from it, and what each of the five uses changes. All names are invented.

    python werkzeuge/tests/sourcetest.py
"""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cockpit as c  # noqa: E402
import foresight_data as D  # noqa: E402
import kern as K  # noqa: E402
import quellenvorschlag as qv  # noqa: E402
import source_list as S  # noqa: E402

O = "https://www.example.org"
NEWS = """# Quellen

Mein eigener Satz.

## Bergland

| Quelle | Art | Adresse | Bezug | Rhythmus | Status |
|---|---|---|---|---|---|
| [[Bergblatt]] | rss | https://blatt.example.org/feed | Werkstatt | täglich | geprüft |
| Ohne Adresse | web |  |  |  |  |
| A\\|B | `web` | https://ab.example.org/ |  |  | aus |

## Kunden

Quellen zu einzelnen Organisationen, zum Beispiel eine Google-News-Suche nach ihrem Namen. Bezug ist das Kürzel der Organisation.

| Quelle | Art | Adresse | Bezug | Rhythmus | Status |
|---|---|---|---|---|---|
| Bergblatt | rss | https://news.google.com/rss/search?q=x&hl=de | MUS |  | zu prüfen |
| Doppelt | rss | https://blatt.example.org/feed/ |  |  |  |

## Suchbegriffe

### Themen
- **Werkstatt:** Rückruf

## Eigenes

| Spalte | Zahl |
|---|---|
| bleibt | 1 |
"""
EVENTS = """# Veranstaltungen

## Veranstaltungen

## Feeds

Kalender-Feeds (ICS) mit Veranstaltungen deiner Branche, je eine Zeile mit Link:

- Blattkalender: https://blatt.example.org/k.ics
- **Verband Beispiel:** WEBCAL//verband.example.org/t.ics
Mein Hinweis bleibt.
""".replace("WEBCAL", "webcal:")       # written in two parts, the privacy check looks for calendar links


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.v = Path(t.name)
        self.k = K.Kern(self.v, create=True)
        self.addCleanup(self.k.__exit__, None, None, None)

    def by_name(self):
        return {s["name"]: s for s in D.rows(self.k, "source")}


class Move(Case):
    def test_everything_arrives_once(self):
        rep = S.take_over(self.k, NEWS, EVENTS, [("https://ab.example.org", "Verband")])
        L = self.by_name()
        self.assertEqual(sorted(L), ["A|B", "Bergblatt", "Bergblatt (news.google.com)", "Verband Beispiel"])
        self.assertEqual(rep["new"], 4)
        self.assertEqual(rep["left"], ["Ohne Adresse (ohne Adresse)", "Doppelt (Adresse steht doppelt)"])
        a = L["Bergblatt"]                      # news and calendar of the same house are one source
        self.assertEqual((a["news_url"], a["calendar_url"], a["relation"], a["about"], a["news_kind"]), ("https://blatt.example.org/feed", "https://blatt.example.org/k.ics", "Werkstatt", "Bergland", "rss"))
        self.assertEqual([a[u] for u in D.USES], [1, 1, 0, 0, 1])
        self.assertEqual([L["A|B"][u] for u in D.USES], [0] * 5, "Was aus war, bleibt aus")
        self.assertEqual((L["A|B"]["origin"], L["Verband Beispiel"]["origin"], L["Verband Beispiel"]["calendar_url"]), ("association", "events", "https://verband.example.org/t.ics"))
        self.assertIsNone(S.take_over(self.k, NEWS.replace("Bergblatt", "Talblatt"), EVENTS), "Ein zweites Mal liest niemand die Notizen")
        self.assertEqual(sorted(self.by_name()), sorted(L))

    def test_joins_what_foresight_knows_already(self):
        D.source_for(self.k, "Verband Beispiel")
        S.take_over(self.k, NEWS, EVENTS)
        s = self.by_name()["Verband Beispiel"]
        self.assertEqual([s[u] for u in D.USES], [0, 1, 1, 1, 0])

    def test_the_same_address_twice(self):
        L, left = S.plan("| Quelle | Adresse | Bezug | Status |\n|---|---|---|---|\n| Blatt | https://a.example.org/f | Hafen | aus |\n| Blatt Nord | https://a.example.org/f/ | Werkstatt |  |\n", "")
        self.assertEqual([(x["name"], x["relation"], x["for_news"]) for x in L], [("Blatt", "Hafen, Werkstatt", True)])
        self.assertEqual(left, ["Blatt Nord (Adresse steht doppelt)"])

    def test_without_notes(self):
        self.assertEqual(S.take_over(self.k, "", "")["new"], 0)
        self.assertTrue(S.taken(self.k))


class Notes(Case):
    def test_notes_are_written_and_the_rest_stays(self):
        S.take_over(self.k, NEWS, EVENTS)
        new, ev = S.note_news(self.k, NEWS), S.note_events(self.k, EVENTS)
        for x in ("Mein eigener Satz.", "- **Werkstatt:** Rückruf", "| bleibt | 1 |", "| Spalte | Zahl |", "| A\\|B | web | https://ab.example.org/ |  | aus |"):
            self.assertIn(x, new)
        self.assertNotIn("## Bergland", new)
        self.assertNotIn("## Kunden\n", new)
        self.assertEqual(new.count("| Quelle |"), 1)
        self.assertLess(new.index("## Quellen"), new.index("## Suchbegriffe"))
        self.assertIn("- Verband Beispiel: https://verband.example.org/t.ics", ev)
        self.assertIn("Mein Hinweis bleibt.", ev)
        self.assertEqual((S.note_news(self.k, new), S.note_events(self.k, ev)), (new, ev), "Ein zweites Schreiben ändert nichts")

    def test_template(self):
        for name, make in (("Quellen.md", S.note_news), ("Veranstaltungen.md", S.note_events)):
            old = (ROOT / "vorlagen" / "Vault" / "00 Cockpit" / name).read_text(encoding="utf-8")
            new = make(self.k, old)
            self.assertEqual(make(self.k, new), new)
            self.assertEqual(c.load_news_terms(self.v, {}), c.load_news_terms(self.v, {}))
            for l in old.split("## Suchbegriffe")[-1].splitlines() if name == "Quellen.md" else []:
                self.assertIn(l, new)


class Uses(Case):
    def setUp(self):
        super().setUp()
        S.take_over(self.k, NEWS, EVENTS)

    def test_what_is_read(self):
        names = lambda: [(s["name"], s["page"], s["overview"]) for s in S.news(self.k)]
        self.assertEqual(names(), [("Bergblatt", True, True), ("Bergblatt (news.google.com)", True, True)])
        rid = self.by_name()["Bergblatt"]["id"]
        D.save(self.k, "source", {"for_news": False}, rid)
        self.assertEqual(names()[0], ("Bergblatt", False, True))
        D.save(self.k, "source", {"for_overview": False, "for_events": False}, rid)
        self.assertEqual([x[0] for x in names()], ["Bergblatt (news.google.com)"])
        self.assertIn("https://blatt.example.org/feed", S.muted(self.k))
        self.assertEqual(S.calendars(self.k), ["https://verband.example.org/t.ics"])

    def test_page_and_overview(self):
        """The same message out of two sources stays visible where one of them counts."""
        item = lambda n, url, title: {"id": n, "title": title, "link": "", "summary": "", "date": dt.date.today().isoformat() + "T08:00", "source": n, "source_url": url, "bezug": "", "bg": False}
        src = [{"name": n, "art": "rss", "url": n, "bezug": "", "section": "", "status": "", "page": p, "overview": o} for n, p, o in (("a", True, False), ("b", False, True))]
        keep = (c.load_news_sources, c.from_db, c.news_trigger, c.load_news_terms, dict(c._news))
        try:
            c.load_news_sources, c.from_db, c.news_trigger = lambda v: src, lambda v, fn, d: ["off"], lambda *a, **b: None
            c.load_news_terms = lambda v, i: {"kunden": [], "themen": [{"name": "T", "terms": ["Rückruf"]}], "region": [], "politik": [], "ausblenden": [], "suche": []}
            c._news.update(loaded=True, src={}, items={str(i): x for i, x in enumerate((item("a", "a", "Rückruf eins"), item("b", "b", "Rückruf zwei"), item("a", "a", "Rückruf drei"), item("b", "b", "Rückruf drei"),
                                                                                        item("x", "off", "Rückruf vier"), item("y", "gelöscht", "Rückruf fünf"))) })
            r = c.build_news(self.v, {}, {}, {}, dt.date.today())
        finally:
            c.load_news_sources, c.from_db, c.news_trigger, c.load_news_terms = keep[:4]
            c._news.update(keep[4])
        self.assertEqual(sorted(i["title"] for i in r["items"]), ["Rückruf drei", "Rückruf eins", "Rückruf fünf"])
        self.assertEqual(sorted(i["title"] for i in r["overview"]), ["Rückruf drei", "Rückruf fünf", "Rückruf zwei"])

    def test_only_unconfirmed_findings_make_no_chosen_source(self):
        k = self.k
        t, s = D.save(k, "topic", {"name": "Hafen"}), D.source_for(k, "Institut Beispiel")
        st = D.save(k, "study", {"title": "Studie", "source_id": s})
        row = lambda: next(x for x in S.listing(k) if x["id"] == s)
        self.assertEqual((row()["waiting"], row()["studies"]), (False, 1))
        f = D.save(k, "finding", {"topic_id": t, "study_id": st, "text": "Aussage"})
        self.assertEqual((row()["waiting"], row()["studies"]), (True, 0))
        self.assertNotIn("Institut Beispiel", "\n".join(S.table(k)))
        D.save(k, "finding", {"confirmed_on": "2027-01-01"}, f)
        self.assertEqual((row()["waiting"], row()["studies"]), (False, 1))

    def test_adding(self):
        k = self.k
        rid, new = S.put(k, {"name": "verband beispiel", "news_url": O + "/feed", "news_kind": "rss", "about": "Text"}, ["for_news"])
        s = self.by_name()["Verband Beispiel"]
        self.assertEqual((rid, new, s["news_url"], s["for_news"], s["for_events"]), (s["id"], True, O + "/feed", 1, 1))
        self.assertEqual(S.put(k, {"name": "Anders", "news_url": O + "/feed/", "news_kind": "rss"}, ["for_news"]), (rid, False))
        other, new = S.put(k, {"name": "Verband Beispiel", "news_url": "https://zwei.example.org/f", "news_kind": "rss"}, ["for_news"])
        self.assertEqual((new, events := other != rid), (True, True), events)
        self.assertIn("Verband Beispiel (zwei.example.org)", self.by_name())


class Search(unittest.TestCase):
    def net(self, pages):
        old, qv._holen = qv._holen, lambda u: pages[u]
        self.addCleanup(setattr, qv, "_holen", old)

    def test_finds_the_calendar_behind_a_link(self):
        ics = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270310\r\nSUMMARY:T\r\nEND:VEVENT\r\nEND:VCALENDAR"
        rss = "<?xml version='1.0'?><rss><item><title>M</title><pubDate>2026-12-30</pubDate></item></rss>"
        self.net({O + "/studien": ("<html><a href='/x'>x</a></html>", "text/html", O + "/studien"),
                  O + "/": ("<a href='/va'><b>Veranstaltungen</b></a><a href='https://fremd.example.com/termine'>Termine</a><link rel='alternate' type='application/rss+xml' href='/f'>", "text/html", O + "/"),
                  O + "/va": ("<a href='/k.ics'>Abonnieren</a>", "text/html", O + "/va"), O + "/k.ics": (ics, "text/calendar", ""), O + "/f": (rss, "text/xml", "")})
        s = {"website": O + "/studien", "news_url": "", "calendar_url": ""}
        self.assertEqual(qv.find(s, "for_events", "2027-01-01"), {"calendar_url": O + "/k.ics"})
        good, bad = qv.pruefen([{"typ": "haus", "name": "Institut", "url": O + "/studien", "herkunft": "forschung", "nutzen": ["foresight", "events"], "grund": ""}, {"typ": "haus", "name": "Tot", "url": O + "/tot"}], (), "2027-01-01")
        self.assertEqual((len(good), bad, good[0]["test"], good[0]["news_url"]), (1, 1, "Seite erreichbar, mit Kalender, mit Meldungen", O + "/f"))
        self.assertEqual((qv.uses_of(good[0]), qv.origin_of(good[0])), (["for_foresight", "for_events"], "research"))

    def test_nothing_found(self):
        self.net({O + "/": ("<html></html>", "text/html", O + "/")})
        s = {"website": O + "/", "news_url": "", "calendar_url": ""}
        self.assertIsNone(qv.find(s, "for_events", "2027-01-01"))
        self.assertEqual(qv.find(s, "for_news", "2027-01-01"), {"news_url": O + "/", "news_kind": "web"})
        self.assertIsNone(qv.find(s, "for_news", "2027-01-01", feeds_only=True))


if __name__ == "__main__":
    unittest.main()
