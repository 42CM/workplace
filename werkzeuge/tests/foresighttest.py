"""The calculation behind Foresight, without interface, network and real vault.

    python werkzeuge/tests/foresighttest.py

All names, topics and numbers are invented.
"""
import datetime as dt
import json
import hashlib
import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

os.environ["BRIEFING_DATA"] = tempfile.mkdtemp(prefix="wp-foresighttest-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import cockpit as c  # noqa: E402
import foresight as F  # noqa: E402
import foresight_data as D  # noqa: E402
import kern  # noqa: E402
import study_search as S  # noqa: E402
import task_match  # noqa: E402
import topic_ideas as I  # noqa: E402
import topic_words as W  # noqa: E402
import task_match  # noqa: E402

c.PATHS.update(c.WP_PATHS)
TODAY = dt.date(2027, 1, 1)
CITY = "Projekte/Stadt Musterstadt/"
SERIES = [(2021, 11), (2023, 12), (2024, 20), (2025, 26), (2026, 37)]
TOPICS = [{"id": "h", "words": ["Hafenlogistik"], "subs": [{"id": "k", "words": ["Kranführung"]}]}, {"id": "b", "words": ["Bienenzucht"]}]


def vault(files):
    root = Path(tempfile.mkdtemp(prefix="foresight-"))
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def counted(files, demand=(), today=TODAY):
    return F.count(*F.read_work(vault(files), demand), TOPICS, today)


class OwnState(unittest.TestCase):
    def test_counts_from_the_start_of_the_vault(self):
        """A project stays in the count for good, whenever it was. The curve begins with the first dated project."""
        files = {CITY + "Kai/2023-06-01 Notiz.md": "Hafenlogistik " * 3, CITY + "Mole/2026-12-20 Notiz.md": "Hafenlogistik " * 3}
        for today in (dt.date(2026, 12, 31), TODAY):                       # the new year changes nothing
            r = counted(files, today=today)
            self.assertEqual((r["since"], r["all"]), ("2023-06-01", 2))
            self.assertEqual((r["topics"]["h"]["projects"], r["topics"]["h"]["active"]), ([1, 1, 1, 2], [1, 0, 0, 1]))

    def test_empty_vault(self):
        r = counted({"Tage/2026/2026-05-02.md": "Nichts"})
        self.assertEqual((r["all"], F.score(F.measures(r)["h"])), (0, [0]))

    def test_periods(self):
        self.assertEqual([F.period(d, TODAY, 5) for d in ("2027-01-01", "2026-01-02", "2025-12-30", "2022-01-05", "2021-06-01", "2027-02-01")], [4, 4, 3, 0, 0, None])

    def test_one_project_counts_once(self):
        r = counted({CITY + "Kai/2026-0%d-01 Notiz.md" % i: "Hafenlogistik " * 5 for i in range(1, 6)})
        self.assertEqual((r["topics"]["h"]["projects"][-1], r["all"]), (1, 1))

    def test_passing_mention_does_not_count(self):
        r = counted({CITY + "Kai/2026-05-01 Notiz.md": "Einmal Hafenlogistik."})
        self.assertEqual(r["topics"]["h"]["projects"][-1], 0)

    def test_title_counts(self):
        r = counted({CITY + "Hafenlogistik/2026-05-01 Notiz.md": "Kurz."})
        self.assertEqual(r["topics"]["h"]["projects"][-1], 1)

    def test_words(self):
        """The same rule as for news, apart from „A + B“, which is counted here."""
        for word, text in (("Hafen", "Hafen hafen Hafenbau Binnenhafen"), ("Logistik", "Logistikzentrum Hafenlogistik LOGISTIK"), ("KAI", "KAI Kai KAIs"), ("Übung", "übung Übungen")):
            self.assertEqual(F._hits([word], F._Text(text)), len(c.term_rx(word).findall(text)), word)
        self.assertEqual(F._hits(["Kai + Kran"], F._Text("Kai Kran Kai")), 1)

    def test_subtopic(self):
        r = counted({CITY + "Kai/2026-05-01 Notiz.md": "Kranführung " * 3, CITY + "Alt/2023-05-01 Notiz.md": "Kranführung " * 3, "Tage/2026/2026-05-02.md": "Kranführung geübt"})
        self.assertEqual(r["topics"]["h"]["subs"]["k"], {"projects": 2, "days": 1})

    def test_private_stays_out(self):
        text = "Bienenzucht " * 4
        r = counted({"Projekte/Privat/Garten/2026-05-01 Notiz.md": text, "Ressourcen/Privates/2026-05-01 Notiz.md": text,
                     CITY + "Garten/2026-05-01 Notiz.md": text, CITY + "Garten/Projekt.md": "---\nkennzeichen: privat\n---\n"})
        self.assertEqual((r["topics"]["b"]["projects"][-1], r["all"]), (0, 0))

    def test_very_old_date_does_not_stretch_the_curve(self):
        r = counted({CITY + "Hafenlogistik/1949-05-01 Notiz.md": "Kurz."})["topics"]["h"]
        self.assertEqual(r["projects"], [1] * F.MOST_PERIODS)

    def test_future_date_is_not_counted(self):
        r = counted({CITY + "Hafenlogistik/2028-05-01 Notiz.md": "Kurz."})
        self.assertEqual((r["topics"]["h"]["projects"], r["topics"]["h"]["all"], r["all"]), ([0], 0, 0))

    def test_talk_and_demand(self):
        r = counted({CITY + "Hafenlogistik/2024-05-01 Notiz.md": "Kurz.", CITY + "Hafenlogistik/2026-05-01 Vortrag.md": "Kurz."},
                    [(CITY + "Hafenlogistik/Projekt.md", "2025-03-01"), ("Projekte/Weg/Weg/Weg.md", "2025-03-01")])["topics"]["h"]
        self.assertEqual((r["sharing"], r["demand"]), ([0, 0, 1], [0, 1, 1]))

    def test_reading_changes_nothing(self):
        root = vault({CITY + "Kai/2026-05-01 Notiz.md": "Hafenlogistik " * 3})
        look = lambda: {p: (hashlib.md5(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}
        before = look()
        F.count(*F.read_work(root), TOPICS, TODAY)
        self.assertEqual(before, look())

    def test_score(self):
        m = F.measures(counted({CITY + "Hafenlogistik/2026-05-01 Notiz.md": "Kurz."}))
        self.assertEqual(round(m["h"]["practice"][-1]), 33)                # one project is not 100, the strongest topic needs three
        self.assertAlmostEqual(F.score(m["h"])[-1], .4 * 20 + .4 * 100 / 3)
        self.assertEqual(F.score(m["b"])[-1], 0)
        self.assertIsNone(F.score(m["h"], {}))
        low, high = F.score_range(m["h"])
        self.assertTrue(low <= F.score(m["h"])[-1] <= high)
        self.assertEqual(F.score_range(m["h"]), (low, high))               # the same every time


class Rules(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual([F.threshold(n) for n in (67, 20, 3, 0)], [8, 2, 2, 2])

    def test_relevance(self):
        for want, args in (("now", (8, 67, True, None)), ("gap", (7, 67, True, 3)), ("watch", (30, 67, False, 1.5)), ("quiet", (30, 67, False, 1.4)), ("quiet", (0, 67, False, None)),
                           ("open", (None, 67, True, 2))):
            self.assertEqual(F.relevance(*args), want)

    def test_advice(self):
        up, down = [0, 1, 2, 4, 6], [0, 2, 4, 5, 2]
        for want, args in (("let_go", (80, down, True, True)), ("ask_first", (80, up, False, False)), ("check_offer", (80, up, True, True)), ("offer", (80, up, True, True, True)),
                           ("extend", (40, up, True, True, True)), ("deepen", (80, up, True, False)), ("watch", (40, up, True, False))):
            self.assertEqual(F.advice(*args), want)


class Research(unittest.TestCase):
    def setUp(self):
        F.CACHE.unlink(missing_ok=True)

    def test_growth_uses_complete_years(self):
        total = {str(y): 1_000_000 for y in range(2015, 2028)}
        years = {"2022": 50, "2025": 150, "2026": 3, "2027": 0}
        self.assertAlmostEqual(F.growth(years, total, TODAY), 3)
        self.assertIsNone(F.growth({"2022": 1, "2025": 19}, total, TODAY))
        self.assertEqual(F.share(years, total, TODAY)[-2:], [(2026, 3.0), (2027, 0.0)])

    def test_cache_and_error(self):
        asked = []

        def fetch(q):
            asked.append(q)
            if q == "bad":
                raise OSError("offline")
            return {"2025": 5}
        r = F.research(["port  logistics", "bad", "after"], fetch, now=1e9)
        self.assertEqual((asked, r["missing"], bool(r["error"])), (["", "port logistics", "bad"], ["bad", "after"], True))
        asked.clear()
        r = F.research(["port logistics"], fetch, now=1e9 + 86400)
        self.assertEqual((asked, r["years"]["port logistics"], r["error"]), ([], {"2025": 5}, ""))
        F.research(["port logistics"], fetch, now=1e9 + 31 * 86400)
        self.assertEqual(asked, ["", "port logistics"])

    def test_limit_per_run(self):
        asked = []
        F.research(["w%d" % i for i in range(90)], lambda q: asked.append(q) or {}, now=1e9)
        self.assertEqual(len(asked), F.PER_RUN)


class Outlook(unittest.TestCase):
    def test_needs_five_years(self):
        self.assertEqual(F.outlook(SERIES[1:], 2030), {})
        self.assertEqual(F.market({"a": SERIES[1:]}, 2030)["years"], {})
        self.assertEqual(F.market({}, 2030), {"lead": None, "years": {}})

    def test_span(self):
        o = F.outlook(SERIES, 2040)
        self.assertEqual(list(o), [2027, 2028, 2029, 2030, 2031])          # not further than tested
        for v in o.values():
            self.assertEqual(list(v), sorted(v))
            self.assertTrue(0 < v[0] and v[4] < 100)
        width = [v[4] - v[0] for v in o.values()]
        self.assertEqual(width, sorted(width))

    def test_same_as_the_draft(self):
        """The approved draft showed 44 to 92 percent for the end of 2030. A value of a year stands in its middle, the end lies between two years."""
        v = F.market({"office": SERIES, "association": [(2024, 20), (2025, 36), (2026, 57)]}, 2031)["years"]
        end = [F._percent((F._logit(v[2030][i]) + F._logit(v[2031][i])) / 2) for i in (0, 4)]
        self.assertEqual([round(x) for x in end], [44, 92])

    def test_clients(self):
        o = F.clients_outlook((2026, 16), SERIES, 2030)
        self.assertEqual(list(o.values()), sorted(o.values()))
        self.assertTrue(16 < o[2027] < F.outlook(SERIES, 2030)[2027][2])

    def test_backtest(self):
        self.assertEqual([(r[0], r[4]) for r in F.backtest(SERIES)], [(2025, 26), (2026, 37)])


class Data(unittest.TestCase):
    """Topics, studies and findings in a database in memory."""
    def setUp(self):
        F.CACHE.unlink(missing_ok=True)
        self.k = kern.Kern(Path(tempfile.mkdtemp(prefix="foresight-")), path=":memory:")
        self.top = D.save(self.k, "topic", {"name": "Hafenlogistik", "research_words": "port logistics; harbour"})
        self.sub = D.save(self.k, "topic", {"name": "Kranführung", "parent_id": self.top})
        self.study = D.save(self.k, "study", {"title": "Hafenstudie", "url": "https://example.org/hafen", "grade": "B", "sample": "1200"})

    def tearDown(self):
        self.k.close()

    def finding(self, **v):
        return D.save(self.k, "finding", dict({"topic_id": self.top, "study_id": self.study, "text": "Anteil digitaler Häfen", "confirmed_on": "2027-01-01"}, **v))

    def series(self, **more):
        return [self.finding(series="Häfen", unit="%", value=v, measured=y, **more) for y, v in SERIES]

    def view(self, files=None, app=None, **kw):
        return D.view(self.k, vault(files or {}), app or {}, 2031, TODAY, **kw)

    def refused(self, table, data, rid=None):
        with self.assertRaises(self.k.Error):
            D.save(self.k, table, data, rid)

    def undo(self):
        self.k.undo(self.k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0])

    def test_wrong_values_are_refused(self):
        before = list(self.k.db.iterdump())
        for table, data, rid in (("topic", {"name": " "}, None), ("topic", {"name": "hafenlogistik"}, None), ("topic", {"name": "Dritte Ebene", "parent_id": self.sub}, None),
                                 ("topic", {"parent_id": self.top}, self.top), ("study", {"title": "X Y", "url": "javascript:alert(1)"}, None), ("study", {"title": "Doppelt", "url": "https://example.org/hafen/"}, None),
                                 ("study", {"title": "X Y", "published_on": "2026-13"}, None), ("study", {"title": "X Y", "grade": "E"}, None), ("study", {"title": "X Y", "sample": "viele"}, None),
                                 ("finding", {"topic_id": "top-x", "study_id": self.study, "text": "Text"}, None)):
            self.refused(table, data, rid)
        for v in ({"value": 5}, {"measured": 2026}, {"value": "nan", "measured": 2026}, {"value": 120, "unit": "%", "measured": 2026}, {"value": 5, "measured": 26}, {"confirmed_on": "gestern"}, {"text": ""}):
            with self.assertRaises(self.k.Error):
                self.finding(**v)
        other = D.save(self.k, "topic", {"name": "Bienenzucht"})
        self.refused("topic", {"parent_id": other}, self.top)                 # has a subtopic of its own
        D.delete(self.k, "topic", other)
        self.assertEqual([x for x in self.k.db.iterdump() if "INSERT" in x and "protokoll" not in x and other not in x and "sqlite_seq" not in x],
                         [x for x in before if "INSERT" in x and "protokoll" not in x and "sqlite_seq" not in x])

    def test_delete_and_take_back(self):
        self.finding(topic_id=self.sub)
        D.delete(self.k, "topic", self.top)
        self.assertEqual((D.rows(self.k, "topic"), D.rows(self.k, "finding"), self.view()["topics"]), ([], [], []))
        self.undo()
        self.assertEqual((len(D.rows(self.k, "topic")), len(D.rows(self.k, "finding"))), (2, 1))
        D.save(self.k, "study", {"title": "Anders"}, self.study)
        self.undo()
        self.assertEqual(D.rows(self.k, "study")[0]["title"], "Hafenstudie")

    def test_only_confirmed_and_chosen_sources_count(self):
        n = lambda: [len(D.counting(self.k)[t]) for t in (self.top, self.sub)]
        f = self.finding(topic_id=self.sub, client_group="Häfen", confirmed_on=None)
        self.assertEqual(n(), [0, 0])
        D.save(self.k, "finding", {"confirmed_on": "2027-01-01"}, f)
        self.assertEqual(n(), [1, 1])
        for where in (self.top, self.sub):
            D.switch(self.k, where, self.study, True)
            self.assertEqual(n(), [0, 0])
            D.switch(self.k, where, self.study, False)
        D.save(self.k, "study", {"off": True}, self.study)
        self.assertEqual(n(), [0, 0])
        D.save(self.k, "study", {"off": False}, self.study)
        D.save(self.k, "finding", {"text": "Etwas anderes"}, f)               # the user confirmed the former text
        self.assertEqual(n(), [0, 0])

    def test_source(self):
        """One source for all studies of a publisher. Its two switches decide what counts, a study without a source counts as before."""
        src = D.source_for(self.k, "Institut Muster", True)
        self.assertEqual((D.source_for(self.k, " institut  MUSTER "), D.source_for(self.k, " "), len(D.rows(self.k, "source"))), (src, None, 1))
        self.finding()
        self.finding(client_group="Häfen")
        n = lambda: sorted(f["client_group"] for f in D.counting(self.k)[self.top])
        self.assertEqual(n(), ["", "Häfen"])
        D.save(self.k, "study", {"source_id": src}, self.study)
        for use, left in (("for_foresight", ["Häfen"]), ("for_clients", [""])):
            D.save(self.k, "source", {use: False}, src)
            self.assertEqual(n(), left)
            self.undo()
        self.assertEqual(n(), ["", "Häfen"])
        with self.assertRaises(self.k.Error):
            D.delete(self.k, "source", src)                                     # has a study
        D.save(self.k, "study", {"source_id": None}, self.study)
        D.delete(self.k, "source", src)
        self.refused("study", {"source_id": src}, self.study)
        news = D.save(self.k, "source", {"name": "Hafenblatt", "news_url": "https://example.org/feed/", "news_kind": "rss", "for_news": True})
        for bad in ({"name": "hafenblatt"}, {"name": "X Y", "news_url": "https://example.org/feed"}, {"name": "X Y", "website": "javascript:1"}, {"name": "X Y", "origin": "weg"}, {"name": ""}):
            self.refused("source", bad)
        self.undo()
        self.assertEqual((D.rows(self.k, "source"), bool(news)), ([], True))

    def test_view(self):
        text = "Kranführung in der Hafenlogistik. " * 3
        self.finding(topic_id=self.sub, client_group="Hafenbetriebe", need=True)
        files = {CITY + "Kai %d/2026-05-01 Notiz.md" % i: text for i in range(3)}
        r = self.view(files)
        t = r["topics"][0]
        self.assertEqual((r["projects"], r["since"], t["counted"]["projects"], t["subs"][0]["relevance"]), (3, "2026-05-01", [3], "now"))
        self.assertEqual((t["advice"], r["groups"], t["research"]), ("extend", ["Hafenbetriebe"], None))
        self.assertEqual(self.view()["topics"][0]["subs"][0]["relevance"], "gap")
        self.assertEqual(self.view(files, {"foresight": {"groups": ["Reedereien"]}})["topics"][0]["subs"][0]["relevance"], "quiet")
        self.assertIsNone(self.view(files, {"foresight": {"weights": dict.fromkeys(F.MEASURES, 0)}})["topics"][0]["value"])

    def test_events_of_a_topic(self):
        e = D.save(self.k, "topic_event", {"topic_id": self.sub, "study_id": self.study, "happens_on": "2028-06", "text": "Letzte Fördermittel"})
        for bad in ({"topic_id": self.top, "text": "Ohne Zeitpunkt"}, {"topic_id": self.top, "happens_on": "bald", "text": "Ungenau"}, {"topic_id": self.top, "happens_on": "2028", "text": ""},
                    {"topic_id": "gibt-es-nicht", "happens_on": "2028", "text": "Ohne Thema"}, {"topic_id": self.top, "study_id": "gibt-es-nicht", "happens_on": "2028", "text": "Falscher Beleg"}):
            self.refused("topic_event", bad)
        self.assertEqual([(x["happens_on"], x["text"]) for x in self.view()["events"]], [("2028-06", "Letzte Fördermittel")])
        D.delete(self.k, "topic_event", e)
        self.assertEqual(D.rows(self.k, "topic_event"), [])
        self.undo()
        D.delete(self.k, "topic", self.top)
        self.assertEqual(D.rows(self.k, "topic_event"), [])              # comes and goes with its topic
        self.undo()
        self.assertEqual(len(D.rows(self.k, "topic_event")), 1)

    def test_areas_can_be_left_out(self):
        files = {CITY + "Kai/2026-05-01 Notiz.md": "Hafenlogistik " * 3, "Archiv/Mole/2025-05-01 Notiz.md": "Hafenlogistik " * 3, "Archiv/Privates/2025-05-01 Notiz.md": "Hafenlogistik " * 3}
        r = self.view(files)
        self.assertEqual((r["projects"], [(f["name"], f["notes"], f["off"]) for f in r["folders"]][0]), (2, ("Archiv", 1, False)))
        r = self.view(files, {"foresight_folders_off": ["Archiv"]})
        self.assertEqual((r["projects"], r["folders"][0]["off"]), (1, True))
        self.assertEqual(self.view(files, {"foresight_folders_off": "kaputt"})["projects"], 2)

    def test_only_research_words_leave_the_computer(self):
        asked = []
        r = self.view({CITY + "Kai/2026-05-01 Notiz.md": "Hafenlogistik " * 3}, load=True, fetch=lambda q: asked.append(q) or {str(y): 1000 for y in range(2015, 2028)})
        self.assertEqual(asked, ["", '"port logistics" OR "harbour"'])
        self.assertEqual(r["topics"][0]["research"]["growth"], 1)

    def test_forecast_stays_and_is_checked(self):
        self.series()
        self.assertEqual(D.record(self.k, self.top, 2031, TODAY), 4)           # 2028 to 2031, this year is no forecast
        self.assertEqual(D.record(self.k, self.top, 2031, TODAY), 0)
        for sql in ("UPDATE forecast SET high = 100", "DELETE FROM forecast"):
            with self.assertRaisesRegex(Exception, "frozen"):
                self.k.db.execute(sql)
        self.assertEqual([x["hit"] for x in D.checked(self.k)], [None] * 4)
        low, high = (D.checked(self.k)[0][x] for x in ("low", "high"))
        f = self.finding(series="Häfen", unit="%", value=(low + high) / 2, measured=2028)
        self.assertEqual([x["hit"] for x in D.checked(self.k, dt.date(2029, 1, 1))], [True, None, None, None])
        D.save(self.k, "finding", {"value": high + 1, "confirmed_on": "2029-01-01"}, f)
        self.assertEqual(D.checked(self.k, dt.date(2029, 1, 1))[0]["hit"], False)

    def test_a_forecast_of_others_is_no_measurement(self):
        self.series()
        before = self.view()["topics"][0]["market"]
        other = D.save(self.k, "study", {"title": "Ausblick", "kind": "projection", "published_on": "2025-03"})
        for y, v in ((2024, 20), (2026, 70), (2030, 90)):
            self.finding(series="Häfen", unit="%", value=v, measured=y, study_id=other)
        r = self.view()
        self.assertEqual([(f["measured"], f["projected"]) for f in r["findings"] if f["study_id"] == other], [(2024, False), (2026, True), (2030, True)])
        self.assertEqual(r["topics"][0]["market"]["Häfen"]["points"][other], [(2024, 20)])
        self.assertEqual(r["topics"][0]["market"]["Häfen"]["years"], before["Häfen"]["years"])

    def test_topics_are_merged_and_taken_apart_again(self):
        big = D.save(self.k, "topic", {"name": "Schifffahrt", "words": "Schiff"})
        D.switch(self.k, self.top, self.study, True)
        self.finding(topic_id=self.sub)
        files = {CITY + "P%d/2026-0%d-01 Notiz.md" % (i, i): "Schiff " * 3 + ("Hafenlogistik " * 3 if i < 4 else "") for i in range(1, 6)}
        r = self.view(files)
        self.assertEqual(r["near"], [{"topic": self.top, "into": big, "shared": 3, "of": 3}])
        said = task_match.refuse_topic(self.k, D.pair("Hafenlogistik", "Schifffahrt"))
        self.assertEqual(self.view(files)["near"], [])
        task_match.ask_again(self.k, [said])
        was = [dict(t, changed=None) for t in D.rows(self.k, "topic")]
        back = D.merge(self.k, self.top, big)
        self.assertEqual({t["name"]: (t["parent_id"], t["words"]) for t in D.rows(self.k, "topic")}, {"Hafenlogistik": (big, ""), "Kranführung": (big, ""), "Schifffahrt": (None, "Schiff; Hafenlogistik")})
        self.assertEqual(D.counting(self.k)[big], [])                     # a study that was switched off stays off
        for a, b in ((self.top, big), (big, big)):
            with self.assertRaises(self.k.Error):
                D.merge(self.k, a, b)
        D.unmerge(self.k, self.top, back)
        self.assertEqual([dict(t, changed=None) for t in D.rows(self.k, "topic")], was)
        self.assertEqual(D._rows(self.k, "SELECT topic_id FROM topic_study_off"), [{"topic_id": self.top}])

    def test_market_and_clients_stay_apart(self):
        self.series(client_group="Hafenbetriebe")
        self.assertEqual((self.view()["topics"][0]["market"], D.record(self.k, self.top, 2031, TODAY)), ({}, 0))

    def test_settings(self):
        self.assertEqual(D.settings({}), {"weights": F.WEIGHTS, "groups": []})
        self.assertEqual(D.settings({"foresight": {"weights": {"depth": "viel"}}}), {"weights": F.WEIGHTS, "groups": []})
        with self.assertRaises(ValueError):
            D.clean_settings({"weights": {"depth": 101}})

    def test_counts_again_only_after_a_change(self):
        root, calls, real = vault({CITY + "Kai/2026-12-20 Notiz.md": "Hafenlogistik " * 3}), [], F.count
        look = lambda day=TODAY: D.view(self.k, root, {}, 2031, day)["topics"][0]["counted"]["projects"][-1]
        with mock.patch.object(F, "count", side_effect=lambda *a: calls.append(1) or real(*a)):
            self.assertEqual([look(), look(), len(calls)], [1, 1, 1])
            (root / CITY / "Mole").mkdir()
            (root / CITY / "Mole/2026-12-21 Notiz.md").write_text("Hafenlogistik " * 3, encoding="utf-8")
            self.assertEqual([look(), len(calls)], [2, 2])
            D.save(self.k, "topic", {"words": "Kaimauer"}, self.top)
            self.assertEqual([look(), len(calls)], [0, 3])

    def test_proposals_from_tags(self):
        """A tag in three projects is proposed, a client, an existing topic and a refused one are not."""
        files = {CITY + "P%d/2026-0%d-01 Notiz.md" % (i, i): "---\ntags: [bienen-zucht, stadt-musterstadt, hafenlogistik, einmal%d]\n---\nText" % i for i in range(1, 4)}
        L = D.proposals(self.k, vault(files), TODAY)
        self.assertEqual([(x["name"], x["projects"], x["from"]) for x in L], [("Bienen zucht", 3, "tags")])
        said = task_match.refuse_topic(self.k, L[0]["name"])
        self.assertEqual(D.proposals(self.k, vault(files), TODAY), [])
        task_match.ask_again(self.k, [said])
        self.assertEqual(len(D.proposals(self.k, vault(files), TODAY)), 1)
        D.save(self.k, "topic", {"name": L[0]["name"], "words": ";".join(L[0]["words"])})
        self.assertEqual(D.proposals(self.k, vault(files), TODAY), [])

    def test_proposals_from_one_large_project_and_daily_notes(self):
        """A tag in many notes is a topic even if only one project or only daily notes carry it. A tag named like the project itself is not."""
        files = {CITY + "Kai/2026-0%d-01 Notiz.md" % i: "---\ntags: [deichbau, kai]\n---\nText" for i in range(1, 7)}
        files.update({"Tage/2026/2026-05-0%d.md" % i: "---\ntags: [daily, sielbau]\n---\nText" for i in range(1, 7)})
        files["Wissen/Deichbau/Notiz.md"] = "---\ntags: [deichbau]\n---\nText"          # a folder with the name of the topic does not hide it
        L = D.proposals(self.k, vault(files), TODAY)
        self.assertEqual([(x["name"], x["tagged"]) for x in L], [("Deichbau", 7), ("Sielbau", 6)])

    def test_proposals_from_fields_of_work_in_the_text(self):
        """A term nobody set as a tag is proposed if it stands often in three projects. Everyday words and places are not."""
        text = "Das Deichmanagement der Stadt. Kosten des Deichmanagements. Ohne Deichmanagement geht es nicht. " + "Die Projektplanung läuft. " * 3
        files = {CITY + "P%d/2026-0%d-01 Notiz.md" % (i, i): "---\ntags: [workshop, musterstadt, musterstadt-hafen, sielbau]\n---\n" + text for i in range(1, 4)}
        L = D.proposals(self.k, vault(files), TODAY)
        self.assertEqual([(x["name"], x["projects"], x["from"]) for x in L], [("Deichmanagement", 3, "text"), ("Sielbau", 3, "tags")])
        del files[CITY + "P3/2026-03-01 Notiz.md"]
        self.assertEqual(D.proposals(self.k, vault(files), TODAY), [])

    def test_proposals_know_two_spellings_and_abbreviations(self):
        """„foerdermittel“ as a tag and „Fördermittel“ in the text are one proposal. An abbreviation is shown as it is written and comes last, a company stays out."""
        self.k.db.execute("INSERT INTO organisation (id, name, art) VALUES ('org-x', 'Kai & Kran GmbH', 'kunde')")
        files = {CITY + "P%d/2026-0%d-01 Notiz.md" % (i, i): "---\ntags: [foerdermittel, abcd, kai-and-kran]\n---\nFördermittel und ABCD, ABCD" for i in range(1, 4)}
        L = D.proposals(self.k, vault(files), TODAY)
        self.assertEqual([(x["name"], x["projects"]) for x in L], [("Fördermittel", 3), ("ABCD", 3)])
        self.assertEqual(sorted(L[0]["words"]), ["foerdermittel", "fördermittel"])
        D.save(self.k, "topic", {"name": "Fördermittel"})
        self.assertEqual([x["name"] for x in D.proposals(self.k, vault(files), TODAY)], ["ABCD"])

    def test_a_field_of_work_counts_wherever_it_stands(self):
        """Mentioned often in three projects and once in many: it comes before a tag of a few projects."""
        files = {CITY + "P%d/2026-01-01 Notiz.md" % i: "---\ntags: [sielbau]\n---\n" + "Deichmanagement " * 3 for i in range(3)}
        files.update({CITY + "Q%d/2026-01-01 Notiz.md" % i: "---\ntags: [%s]\n---\nEinmal Deichmanagement" % ("sielbau" if i < 6 else "") for i in range(20)})
        self.assertEqual([x["name"] for x in D.proposals(self.k, vault(files), TODAY)], ["Deichmanagement", "Sielbau"])

    def test_one_large_project_does_not_push_the_others_away(self):
        """The tag of one large project in every note comes after a term that stands in many projects, and both are shown."""
        files = {CITY + "Kai/Notiz %d.md" % i: "---\ntags: [sielbau]\ndatum: 2026-01-01\n---\nText" for i in range(90)}
        files.update({CITY + "P%d/2026-01-01 Notiz.md" % i: "---\ntags: [deichbau]\n---\nText" for i in range(30)})
        self.assertEqual([(x["name"], x["tagged"]) for x in D.proposals(self.k, vault(files), TODAY)], [("Deichbau", 30), ("Sielbau", 90)])

    def test_extend(self):
        """Topics with words and subtopics in one step, all or nothing, and back again."""
        names = lambda: [(t["name"], t["words"]) for t in D.rows(self.k, "topic")]
        before = names()
        ids, back = D.extend(self.k, [{"id": self.top, "words": ["Umschlag"]}, {"name": "Deichbau", "subs": [{"name": "Sielbau", "words": ["Siel"]}, {"name": "Warften"}]}])
        self.assertEqual(ids[0], self.top)
        self.assertIn("Umschlag", D.words(next(t["words"] for t in D.rows(self.k, "topic") if t["id"] == self.top)))
        self.assertEqual([x for x in names() if x not in before][-3:], [("Deichbau", ""), ("Sielbau", "Sielbau; Siel"), ("Warften", "")])
        D.take_back(self.k, back)
        self.assertEqual(names(), before)
        with self.assertRaises(self.k.Error):
            D.extend(self.k, [{"name": "Deichbau"}, {"name": "deichbau"}])
        self.assertEqual(names(), before)

    def test_ai_completes_topics(self):
        """Names from the database are not sent, and of the answer only clean new words are left."""
        self.k.db.execute("INSERT INTO organisation (id, name, art) VALUES ('org-1', 'Stadt Musterstadt', 'kunde')")
        ship = D.save(self.k, "topic", {"name": "Schifffahrt", "words": "Schifffahrt; Reederei"})
        client = D.save(self.k, "topic", {"name": "Stadt Musterstadt und Hafen"})
        o = W.complete_order(self.k, [ship, client])
        self.assertEqual(([t["name"] for t in o["topics"]], o["skipped"]), (["Schifffahrt"], [client]))
        self.assertNotIn("Musterstadt", W.complete_prompt(o))
        say = {"1": {"begriffe": ["reederei", "Seefracht", "a;b", 7, "Seefracht"], "englisch": ["shipping"], "unterthemen": [{"name": "Schifffahrt"}, {"name": "Autonome Schiffe", "begriffe": ["Lotsen"], "englisch": []}, "x"]}}
        found = W.complete_parse("Text\nBEGRIFFE: " + json.dumps(say), o)
        self.assertEqual(found, {ship: {"words": ["Seefracht"], "research_words": ["shipping"], "subs": [{"name": "Autonome Schiffe", "words": ["Lotsen"], "research_words": []}]}})
        self.assertIsNone(W.complete_parse("keine Antwort", o))
        D.extend(self.k, [dict(found[ship], id=ship)])
        self.assertEqual(W.open_parts(self.k, found), {})                 # taken: nothing is proposed twice

    def test_ai_completes_subtopics_without_words(self):
        """An old subtopic gets the words it lacks. What already stands there stays, and the way back takes only the new words."""
        top = D.save(self.k, "topic", {"name": "Schifffahrt", "words": "Reederei"})
        bare, half = D.save(self.k, "topic", {"name": "Autonome Schiffe", "parent_id": top}), D.save(self.k, "topic", {"name": "Lotsen", "parent_id": top, "words": "Lotsen; Lotsenboot"})
        D.save(self.k, "topic", {"name": "Werften", "parent_id": top, "words": "Werft", "research_words": "shipyard"})
        o = W.complete_order(self.k, [top])
        self.assertEqual(o["topics"][0]["thin"], ["Autonome Schiffe", "Lotsen"])
        say = {"1": {"begriffe": [], "englisch": [], "unterthemen": [{"name": "autonome schiffe", "begriffe": ["Fernsteuerung"], "englisch": ["autonomous ships"]}, {"name": "Lotsen", "begriffe": ["Anderes"], "englisch": ["pilotage"]}, {"name": "Werften", "begriffe": ["Dock"]}]}}
        found = W.complete_parse("BEGRIFFE: " + json.dumps(say), o)
        left = W.open_parts(self.k, found)[top]["subs"]
        self.assertEqual(left, [{"id": bare, "name": "Autonome Schiffe", "words": ["Fernsteuerung"], "research_words": ["autonomous ships"]}, {"id": half, "name": "Lotsen", "words": [], "research_words": ["pilotage"]}])
        now = lambda: {t["name"]: (t["words"], t["research_words"]) for t in D.rows(self.k, "topic") if t["parent_id"] == top}
        before = now()
        ids, back = D.extend(self.k, [{"id": top, "subs": left}])
        self.assertEqual(now(), {"Autonome Schiffe": ("Autonome Schiffe; Fernsteuerung", "autonomous ships"), "Lotsen": ("Lotsen; Lotsenboot", "pilotage"), "Werften": ("Werft", "shipyard")})
        self.assertEqual(W.open_parts(self.k, found), {})
        D.take_back(self.k, back)
        self.assertEqual(now(), before)
        self.assertRaises(self.k.Error, D.extend, self.k, [{"id": top, "subs": [{"id": top, "words": ["x"]}]}])

    def test_ai_proposes_topics_from_frequent_words(self):
        """Single words only, no client, and a topic needs one of them."""
        files = {CITY + "P%d/2026-0%d-01 Notiz.md" % (i, i): "Das Fördermittelmanagement mit Musterstadt und Geheimniskram%s" % ("" if i == 1 else "x") for i in range(1, 4)}
        o = W.find_order(self.k, vault(files))
        self.assertEqual(o["words"], [("Fördermittelmanagement", 3, 0)])
        self.assertNotRegex(W.find_prompt(o), "Musterstadt|Geheimnis")
        say = [{"name": "Fördermittel", "belege": ["Fördermittelmanagement"], "begriffe": ["Zuwendung"], "englisch": ["grants"], "unterthemen": []}, {"name": "Raumfahrt", "belege": ["Raumfahrt"]}, {"name": o["have"][0], "belege": ["Fördermittelmanagement"]}]
        self.assertEqual(W.find_parse("THEMEN: " + json.dumps(say), o), [{"name": "Fördermittel", "words": ["Fördermittel", "Fördermittelmanagement", "Zuwendung"], "research_words": ["grants"], "subs": []}])

    def test_orders_wait_for_each_other(self):
        """Topics created while the AI works go out together afterwards. Studies are searched for a few topics at a time."""
        import server
        sent, ids = [], [D.save(self.k, "topic", {"name": "Gebiet %d" % i}) for i in range(1, 8)]
        root = Path(tempfile.mkdtemp())
        answer = lambda text: (root / "log").write_text(text, encoding="utf-8") and {"status": "done", "log": str(root / "log")}
        with mock.patch.multiple(server.workplace, kern_on=lambda v: True, kern_read=lambda v, f: f(self.k)), mock.patch.object(server.c, "find_claude", lambda: "x"), mock.patch.dict(server._claude, status="ok"), \
                mock.patch.dict(server._studies, {"running": False}, clear=True), mock.patch.dict(server._topic_words, {}, clear=True), \
                mock.patch.multiple(server, enqueue=lambda kind, o, **kw: sent.append((kind, o)), load_cfg=lambda: {"vault_path": str(root)}, akt_log=lambda *a: None):
            server.topic_words_start(root, self.k, ids[:1])
            server.topic_words_start(root, self.k, ids[1:3])
            self.assertEqual((len(sent), sorted(server.topic_words_state(self.k)["busy"])), (1, sorted(ids[:3])))
            server.topic_words_done(answer('BEGRIFFE: {"1": {"begriffe": ["Anderes Wort"]}}'), sent[0][1])
            self.assertEqual([t["id"] for t in sent[1][1]["topics"]], ids[1:3])
            self.assertEqual(server.topic_words_state(self.k)["parts"][ids[0]]["words"], ["Anderes Wort"])
            server.topic_words_done({"status": "failed", "message": "Aus", "log": ""}, sent[1][1])
            self.assertEqual((server.topic_words_state(self.k)["busy"], server.topic_words_state(self.k)["errors"]), ([], {i: "Aus" for i in ids[1:3]}))
            del sent[:]
            server.studies_start(root, self.k, {})
            for n in range(20):
                if not server._studies["running"]:
                    break
                server.studies_done(answer("STUDIEN: []"), sent[-1][1])
            asked = [t["id"] for kind, o in sent for t in o["topics"]]
            self.assertEqual((len(asked), len(set(asked)), max(len(o["topics"]) for kind, o in sent)), (server._studies["of"], len(asked), server.STUDY_TOPICS))
            self.assertEqual((server._studies["found"], server._studies["error"]), (0, ""))

    def test_clients_get_an_outlook_only_with_the_same_question(self):
        for year, value in SERIES:
            self.finding(series="Anteil", unit="%", value=value, measured=year, confirmed_on="2027-01-01")
        self.finding(client_group="Kommunen", series="Anteil", unit="%", value=20, measured=2026, confirmed_on="2027-01-01")
        self.finding(client_group="Kommunen", series="Andere Frage", unit="%", value=20, measured=2026, confirmed_on="2027-01-01")
        t = self.view()["topics"][0]
        self.assertEqual([(g["series"], bool(g["years"])) for g in t["clients"]], [("Andere Frage", False), ("Anteil", True)])
        self.assertEqual((t["market"]["Anteil"]["points"], len(t["market"]["Anteil"]["check"])), ({self.study: SERIES}, 2))


PAGE = "Hafenmonitor 2026. Im Jahr 2026 hatten 12,5\u00a0Prozent der befragten Kommunen einen Plan f\u00fcr den Hafen. In 2025 only 9 percent of the harbours had cranes."
SAID = {"thema": "Hafenlogistik", "gruppe": "Kommunen", "text": "12,5 % der Kommunen haben einen Hafenplan.", "zitat": "hatten 12,5 Prozent der befragten Kommunen einen Plan", "wert": 12.5, "jahr": 2026, "reihe": "Kommunen mit Plan", "bedarf": True}
FOUND = {"titel": "Hafenmonitor", "herausgeber": "Institut Muster", "url": "https://www.example.org/monitor", "art": "survey", "beleg": "B", "erschienen": "2026-05", "befragte": 400}


class Studies(unittest.TestCase):
    """Studies the AI looks for: what is sent, what is believed, and that nothing counts before the user says yes."""
    setUp, tearDown = Data.setUp, Data.tearDown

    def order(self, **kw):
        return S.order(self.k, **{"names": ["Kommunen"], **kw})

    def answer(self, *studies):
        return S.parse("Ich habe gesucht.\nSTUDIEN: " + json.dumps(list(studies), ensure_ascii=False), self.order())

    def found(self, *said, **study):
        return self.answer(dict(FOUND, aussagen=list(said or [SAID]), **study))

    def test_client_groups_from_names(self):
        for i, name in enumerate(("Stadt Musterstadt", "Landkreis Beispiel", "Muster GmbH", "Irgendwer")):
            self.k.db.execute("INSERT INTO organisation (id, name, art) VALUES (?, ?, 'kunde')", ("org-%d" % i, name))
        self.assertEqual(S.groups(self.k), ["Kommunen", "Unternehmen"])

    def test_names_from_the_database_are_never_sent(self):
        self.k.db.execute("INSERT INTO organisation (id, name, art) VALUES ('org-1', 'Stadt Musterstadt', 'kunde')")
        self.k.db.execute("INSERT INTO person (id, name) VALUES ('per-1', 'Erika Musterfrau')")
        for kw in ({"wish": "Was braucht die stadt musterstadt?"}, {"names": ["Stadt Musterstadt"]}, {"wish": "Frag Erika Musterfrau"}):
            with self.assertRaises(self.k.Error):
                self.order(**kw)
        D.save(self.k, "topic", {"name": "Hafen Stadt Musterstadt"})
        o = self.order()
        self.assertEqual(([t["name"] for t in o["topics"]], o["skipped"]), (["Hafenlogistik"], ["Hafen Stadt Musterstadt"]))
        self.assertNotIn("Musterstadt", S.prompt(o))
        self.assertIn("- Hafenlogistik: Kranführung", S.prompt(o))

    def test_refused_studies_are_not_offered_again(self):
        D.delete(self.k, "study", self.study)
        self.assertEqual(self.found(url="http://example.org/hafen/"), [])

    def test_unreadable_answers(self):
        for text in ("", "STUDIEN: [kaputt]", "STUDIEN: {}"):
            self.assertIsNone(S.parse(text, self.order()))
        self.assertEqual(S.parse("STUDIEN: []", self.order()), [])
        self.assertEqual(self.answer("x", 3, {"titel": "Ohne Adresse", "aussagen": [SAID]}, dict(FOUND, url="file:///etc/passwd", aussagen=[SAID])), [])

    def test_what_does_not_fit_is_left_out(self):
        for wrong in ({"thema": "Fischzucht"}, {"gruppe": "Stadt Musterstadt"}, {"wert": 130}, {"wert": "viel"}, {"jahr": None}, {"zitat": "kurz"}):
            self.assertEqual(self.found(dict(SAID, **wrong)), [], wrong)
        s = self.found(dict(SAID, thema="hafenlogistik › Kranführung"), art="unsinn", beleg="A+", befragte="viele", erschienen="neulich")[0]
        self.assertEqual((s["findings"][0]["topic_id"], s["kind"], s["grade"], s["sample"], s["published_on"]), (self.sub, "", "", None, ""))

    def test_only_what_stands_in_the_source_is_kept(self):
        says = lambda **kw: dict(SAID, **kw)
        good, dropped = S.check(self.found(SAID, says(wert=13), says(jahr=2024), says(zitat="hatten 99 Prozent der befragten Kommunen einen Plan", wert=99),
                                           says(zitat="only 9 percent of the harbours had cranes.", wert=9, jahr=2025)), lambda url: PAGE)
        self.assertEqual(([f["value"] for f in good[0]["findings"]], dropped), ([12.5, 9], 3))

        def gone(url):
            raise OSError("weg")
        self.assertEqual(S.check(self.found(), gone), ([], 1))

    def test_pages_become_text(self):
        self.assertTrue(S.stands(self.found()[0]["findings"][0], S._html("<script>var x='9'</script><p>Im Jahr 2026 hatten <b>12</b>,5&nbsp;Prozent der be\u00adfragten\n Kommunen einen Plan</p>".encode(), None)))
        for url in ("http://127.0.0.1/x", "http://192.168.0.1/", "file:///etc/passwd", "http://rechner/"):
            with self.assertRaises(ValueError):
                S.fetch(url)

    def test_proposals_count_after_the_user_said_yes(self):
        good, _ = S.check(self.found(), lambda url: PAGE)
        self.assertEqual((S.store(self.k, good), S.store(self.k, good)), (1, 0))             # the same study is entered once
        study = next(s["id"] for s in D.rows(self.k, "study") if s["title"] == "Hafenmonitor")
        self.assertEqual(D.counting(self.k)[self.top], [])
        ids = S.confirm(self.k, [f["id"] for f in D.rows(self.k, "finding") if f["study_id"] == study])
        self.assertEqual([(f["id"], f["value"], f["client_group"]) for f in D.counting(self.k)[self.top]], [(ids[0], 12.5, "Kommunen")])
        S.confirm(self.k, ids, False)
        self.assertEqual(D.counting(self.k)[self.top], [])
        house = lambda: [(s["name"], s["for_clients"]) for s in D.rows(self.k, "source")]
        self.assertEqual(house(), [("Institut Muster", 1)])
        back = S.dismiss(self.k, ids)
        self.assertEqual(house(), [])                                     # no empty source is left behind
        self.assertEqual(([s["title"] for s in D.rows(self.k, "study")], D.rows(self.k, "finding")), (["Hafenstudie"], []))
        self.assertEqual(self.found(), [])                                # a no stays a no
        S.restore(self.k, back)
        self.assertEqual(house(), [("Institut Muster", 1)])
        self.assertEqual(([s["id"] for s in D.rows(self.k, "study")][0], [f["id"] for f in D.rows(self.k, "finding")]), (study, ids))

    def test_dismiss_leaves_the_rest_of_a_study(self):
        good, _ = S.check(self.found(SAID, dict(SAID, text="9 % der Häfen haben Kräne.", zitat="only 9 percent of the harbours had cranes.", wert=9, jahr=2025)), lambda url: PAGE)
        S.store(self.k, good)
        one, two = (f["id"] for f in D.rows(self.k, "finding"))
        S.confirm(self.k, [one])
        S.dismiss(self.k, [one, two])                                     # what is confirmed is not taken away
        self.assertEqual(([f["id"] for f in D.rows(self.k, "finding")], len(D.rows(self.k, "study"))), ([one], 2))

    def test_weekly_search(self):
        """Only if switched on and due, and not while a statement waits for an answer."""
        import server
        sent, kept = [], []
        go = lambda due, **kw: server.studies_weekly({"vault_path": "x", "app": {"foresight_next_search": due}, **kw}, TODAY)
        with mock.patch.multiple(server.workplace, kern_on=lambda v: True, kern_read=lambda v, f: f(self.k)), mock.patch.object(server.c, "find_claude", lambda: "x"), \
                mock.patch.dict(server._claude, status="ok"), mock.patch.dict(server._studies, {"running": False}, clear=True), \
                mock.patch.multiple(server, enqueue=lambda kind, *a, **kw: sent.append(kind), save_cfg_patch=kept.append):
            self.assertEqual((go(""), go("2027-01-02"), go("2026-12-01", beispiel=True)), (0, 0, 0))
            f = D.save(self.k, "finding", {"topic_id": self.top, "study_id": self.study, "text": "Wartet noch"})
            self.assertEqual(go("2026-12-01"), 0)
            D.save(self.k, "finding", {"confirmed_on": "2027-01-01"}, f)
            self.assertEqual((go("2027-01-01"), sent, kept), (1, ["studies"], [{"foresight_next_search": "2027-01-08"}]))
            self.assertEqual(go("2027-01-01"), 0)                         # one search at a time

    def test_deleted_topic_leaves_no_empty_study(self):
        good, _ = S.check(self.found(), lambda url: PAGE)
        D.delete(self.k, "topic", self.top)
        self.assertEqual(S.store(self.k, good), 0)
        self.assertEqual([s["title"] for s in D.rows(self.k, "study")], ["Hafenstudie"])


class Ideas(unittest.TestCase):
    """Ideas of the AI for one topic: what is sent, what is believed, and that they wait for an answer."""
    setUp, tearDown, finding, view = Data.setUp, Data.tearDown, Data.finding, Data.view

    def order(self):
        return I.order(self.k, self.view(), self.top)

    def answer(self, o=None, **kinds):
        return I.parse("Kurz überlegt.\nIDEEN: " + json.dumps(kinds, ensure_ascii=False), o or self.order())

    def test_only_confirmed_statements_without_names_are_sent(self):
        self.k.db.execute("INSERT INTO organisation (id, name, art) VALUES ('org-1', 'Stadt Musterstadt', 'kunde')")
        self.finding(text="12,5 % haben einen Plan.", value=12.5, unit="%", measured=2026, series="Plan", client_group="Kommunen", need=1)
        self.finding(text="In der Stadt Musterstadt fehlt ein Kran.")
        self.finding(text="Noch unbestätigt, aber lang genug.", confirmed_on=None)
        o = self.order()
        self.assertEqual([f["text"] for f in o["says"]], ["12,5 % haben einen Plan."])
        text = I.prompt(o)
        self.assertIn("1. [Kommunen, 2026, Bedarf] 12,5 % haben einen Plan. (12,5 %)", text)
        self.assertNotIn("Musterstadt", text)
        D.save(self.k, "topic", {"name": "Hafen Stadt Musterstadt"}, self.top)
        with self.assertRaises(self.k.Error):
            self.order()

    def test_what_does_not_follow_from_the_material_is_left_out(self):
        need, market = self.finding(text="12,5 % haben einen Plan.", value=12.5, unit="%", measured=2026, series="Plan", client_group="Kommunen"), self.finding(text="Der Markt wächst weiter.")
        o, x = self.order(), lambda text, *n: {"text": text, "belege": list(n)}
        self.assertEqual(self.answer(o, offen=[x("Welche Kunden haben schon einen Plan?", 1), x("Warum haben 40 Prozent keinen Plan?", 1), x("Gibt es diese Aussage überhaupt?", 9), x("Zu kurz", 1)],
                                     fortbildung=[x("Ein Beispiel für Hafenpläne selbst durcharbeiten")], angebot=[x("Hafenplan in einer Werkstatt erarbeiten", 1, 2), x("Den wachsenden Markt begleiten helfen", 2), x("Noch ein Angebot ganz ohne Beleg")]),
                         [("open", "Welche Kunden haben schon einen Plan?", [need]), ("learn", "Ein Beispiel für Hafenpläne selbst durcharbeiten", []), ("offer", "Hafenplan in einer Werkstatt erarbeiten", [need, market])])
        self.assertEqual(len(self.answer(o, offen=[x(w + " ist hier die wichtigste offene Frage?") for w in ("Finanzierung", "Zuständigkeit", "Ausbildungsstand", "Winterbetrieb")])), I.MOST)
        for bad in ("nichts", "IDEEN: {kaputt}", "IDEEN: []"):
            self.assertIsNone(I.parse(bad, o))
        self.assertEqual(I.parse('IDEEN: {"offen": "x", "angebot": [1, {"text": "Ohne Belege geht es hier nicht", "belege": [true]}]}', o), [])

    def test_ideas_wait_for_an_answer(self):
        f = self.finding(text="Vielen fehlt ein Plan.", client_group="Kommunen")
        I.store(self.k, self.top, [("open", "Wer hat schon einen Plan?", []), ("learn", "Hafenpläne vergleichen und lesen", []), ("offer", "Hafenplan in einer Werkstatt", [f])])
        ids = {r["kind"]: r["id"] for r in I.rows(self.k)}
        self.assertEqual(I.answer(self.k, ids["open"], "accepted"), ("Hafenlogistik", "Wer hat schon einen Plan?"))
        with self.assertRaises(self.k.Error):                             # a second click makes no second task
            I.answer(self.k, ids["open"], "accepted")
        I.answer(self.k, ids["learn"], "rejected")
        self.assertEqual([(r["kind"], r["status"]) for r in I.rows(self.k)], [("open", "accepted"), ("offer", "open")])
        self.assertEqual(task_match.refused_topics(self.k), [])           # a refused idea is no refused topic
        self.assertEqual(self.answer(fortbildung=[{"text": "Hafenpläne vergleichen und lesen.", "belege": []}]), [])     # a no stays a no
        D.save(self.k, "study", {"off": 1}, self.study)
        self.assertEqual([r["kind"] for r in I.rows(self.k)], ["open"])   # without its statement an offer is not shown
        D.save(self.k, "study", {"off": 0}, self.study)
        I.answer(self.k, ids["learn"], "open", "rejected")
        self.assertEqual(I.store(self.k, self.top, []), 0)
        self.assertEqual(len(I.rows(self.k)), 3)                          # an empty answer takes nothing away
        with mock.patch.object(task_match.tasks, "now", lambda: "2099-01-01T00:00:00"):
            I.store(self.k, self.top, [("open", "Was kostet der Betrieb im Winter?", [])])
        self.assertEqual([r["text"] for r in I.rows(self.k)], ["Was kostet der Betrieb im Winter?"])
        D.delete(self.k, "topic", self.top)
        self.assertEqual((I.rows(self.k), I.store(self.k, self.top, [("open", "Gibt es das Thema noch?", [])])), ([], 0))

    def test_answer_of_the_ai_reaches_the_topic(self):
        import server
        log = Path(tempfile.mkdtemp(prefix="ideas-")) / "log"
        log.write_text('IDEEN: {"offen": [{"text": "Wer kümmert sich um den Betrieb?", "belege": []}]}', encoding="utf-8")
        o = dict(self.order(), vault="x")
        with mock.patch.object(server.workplace, "kern_read", lambda v, f: f(self.k)), mock.patch.object(server, "load_cfg", lambda: {"vault_path": "x"}), \
                mock.patch.object(server, "akt_log", lambda *a: None), mock.patch.dict(server._ideas, clear=True):
            server.ideas_done({"status": "done", "log": str(log)}, o)
            self.assertEqual((server._ideas[self.top], [r["text"] for r in I.rows(self.k)]), ({"found": 1}, ["Wer kümmert sich um den Betrieb?"]))
            server.ideas_done({"status": "failed", "log": str(log), "message": "Kontingent"}, o)
            server.ideas_done({"status": "done", "log": str(log)}, dict(o, vault="y"))
            self.assertIn("anderer Arbeitsbereich", server._ideas[self.top]["error"])


if __name__ == "__main__":
    unittest.main()
