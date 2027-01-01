"""The calculation behind Foresight, without interface, network and real vault.

    python werkzeuge/tests/foresighttest.py

All names, topics and numbers are invented.
"""
import datetime as dt
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["BRIEFING_DATA"] = tempfile.mkdtemp(prefix="wp-foresighttest-")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import cockpit as c  # noqa: E402
import foresight as F  # noqa: E402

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
            self.assertEqual(F._hits([word], (text, text.casefold())), len(c.term_rx(word).findall(text)), word)
        self.assertEqual(F._hits(["Kai + Kran"], ("Kai Kran Kai", "kai kran kai")), 1)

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


if __name__ == "__main__":
    unittest.main()
