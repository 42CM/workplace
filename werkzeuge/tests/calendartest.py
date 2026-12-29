"""Kalender lesen: Serientermine, Ausnahmen, Zeitzonen, Veranstaltungs-Feeds. Ohne laufende App, alle Termine sind erfunden.

    python werkzeuge/tests/calendartest.py
"""
import datetime as dt
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("BRIEFING_DATA", tempfile.mkdtemp(prefix="wp-calendartest-"))
os.environ.setdefault("WORKPLACE_DATA", os.environ["BRIEFING_DATA"])
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import calendar_feed as cf  # noqa: E402
import cockpit as c  # noqa: E402
import einrichtung  # noqa: E402

START, END = dt.datetime(2026, 12, 1), dt.datetime(2027, 4, 30, 23, 59)
BERLIN = "TZID=W. Europe Standard Time"
# So beschreibt Outlook die deutsche Zeitzone in einer Kalenderdatei
ZONE = """BEGIN:VTIMEZONE
TZID:W. Europe Standard Time
BEGIN:STANDARD
DTSTART:16010101T030000
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=10
END:STANDARD
BEGIN:DAYLIGHT
DTSTART:16010101T020000
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=3
END:DAYLIGHT
END:VTIMEZONE
"""


def cal(*events, head=ZONE):
    return ("BEGIN:VCALENDAR\nVERSION:2.0\n" + head + "".join("BEGIN:VEVENT\n%s\nEND:VEVENT\n" % e.strip() for e in events) + "END:VCALENDAR\n").replace("\n", "\r\n")


def ev(day="20261207", rule="", uid="a", title="Runde", more=""):
    return "UID:%s\nSUMMARY:%s\nDTSTART;%s:%sT100000\nDTEND;%s:%sT110000%s%s" % (uid, title, BERLIN, day, BERLIN, day, "\nRRULE:" + rule if rule else "", "\n" + more if more else "")


def starts(*events, **k):
    return [e["start"] for e in cf.events(cal(*events, **k), START, END)]


class Series(unittest.TestCase):
    def test_last_working_day(self):
        self.assertEqual(starts(ev("20261231", "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1")),
                         ["2026-12-31T10:00", "2027-01-29T10:00", "2027-02-26T10:00", "2027-03-31T10:00", "2027-04-30T10:00"])

    def test_first_working_day(self):
        self.assertEqual(starts(ev("20261201", "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=1")),
                         ["2026-12-01T10:00", "2027-01-01T10:00", "2027-02-01T10:00", "2027-03-01T10:00", "2027-04-01T10:00"])

    def test_last_day_of_month(self):
        self.assertEqual(starts(ev("20261231", "FREQ=MONTHLY;BYMONTHDAY=-1")),
                         ["2026-12-31T10:00", "2027-01-31T10:00", "2027-02-28T10:00", "2027-03-31T10:00", "2027-04-30T10:00"])

    def test_working_days_only(self):
        S = starts(ev("20261207", "FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR"))
        self.assertTrue(S and all(dt.datetime.fromisoformat(s).weekday() < 5 for s in S))

    def test_third_thursday_and_every_second_week(self):
        self.assertEqual(starts(ev("20261217", "FREQ=MONTHLY;BYDAY=3TH;COUNT=3")), ["2026-12-17T10:00", "2027-01-21T10:00", "2027-02-18T10:00"])
        self.assertEqual(starts(ev("20261207", "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE;COUNT=4")), ["2026-12-07T10:00", "2026-12-09T10:00", "2026-12-21T10:00", "2026-12-23T10:00"])

    def test_same_time_after_clock_change(self):
        S = starts(ev("20270315", "FREQ=WEEKLY;COUNT=4"))
        self.assertEqual(S, ["2027-03-15T10:00", "2027-03-22T10:00", "2027-03-29T10:00", "2027-04-05T10:00"])

    def test_exceptions(self):
        moved = "UID:a\nSUMMARY:Verlegt\nRECURRENCE-ID;%s:20261221T100000\nDTSTART;%s:20261222T140000\nDTEND;%s:20261222T150000" % ((BERLIN,) * 3)
        gone = "UID:a\nSUMMARY:Runde\nSTATUS:CANCELLED\nRECURRENCE-ID;%s:20261228T100000\nDTSTART;%s:20261228T100000" % ((BERLIN,) * 2)
        E = cf.events(cal(ev("20261207", "FREQ=WEEKLY;COUNT=5", more="EXDATE;%s:20261214T100000" % BERLIN), moved, gone), START, END)
        self.assertEqual([(e["start"], e["title"]) for e in E], [("2026-12-07T10:00", "Runde"), ("2026-12-22T14:00", "Verlegt"), ("2027-01-04T10:00", "Runde")])
        # Die Kennung nennt den ursprünglichen Zeitpunkt, daran erkennt die Datenbank den verlegten Termin wieder
        self.assertEqual([e["kid"] for e in E], ["i:a|2026-12-07T10:00", "i:a|2026-12-21T10:00", "i:a|2027-01-04T10:00"])
        self.assertTrue(all(e["recurring"] for e in E))

    def test_unreadable_rule_keeps_first_date(self):
        self.assertEqual(starts(ev(rule="FREQ=QUATSCH"), ev(uid="b", day="20261208")), ["2026-12-07T10:00", "2026-12-08T10:00"])

    def test_endless_rules_do_not_block(self):
        """Der Maßstab ist eine tägliche Serie seit 1970 auf demselben Rechner. So zählt der Aufwand und nicht, wie schnell der Rechner gerade ist."""
        begin = time.monotonic()
        starts(ev("19700101", "FREQ=DAILY"))
        daily = time.monotonic() - begin
        self.assertLess(daily, 60)
        begin = time.monotonic()
        for rule in ("FREQ=SECONDLY", "FREQ=MINUTELY", "FREQ=DAILY;BYMINUTE=%s;BYSECOND=%s" % ((",".join(map(str, range(60))),) * 2)):
            self.assertEqual(starts(ev(rule=rule)), ["2026-12-07T10:00"])
            self.assertEqual(len(cf.feed_events(cal(ev(rule=rule)), dt.date(2026, 12, 1))), 1)
        starts(ev(rule="FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30"))
        self.assertLess(time.monotonic() - begin, 3 * daily)


class Zones(unittest.TestCase):
    def one(self, start, head=""):
        return starts("UID:z\nSUMMARY:Z\nDTSTART%s" % start, head=head)[0]

    def test_zones(self):
        for start, want in ((";TZID=Eastern Standard Time:20261210T100000", "2026-12-10T16:00"), (";TZID=America/New_York:20261210T100000", "2026-12-10T16:00"),
                            (";TZID=GMT Standard Time:20270412T100000", "2027-04-12T11:00"), (";TZID=GMT Standard Time:20261210T100000", "2026-12-10T11:00"),
                            (":20261210T100000Z", "2026-12-10T11:00"), (":20270412T100000Z", "2027-04-12T12:00"), (":20261210T100000", "2026-12-10T10:00"),
                            (";TZID=Romance Standard Time:20261210T100000", "2026-12-10T10:00"), (";TZID=Unbekannt:20261210T100000", "2026-12-10T10:00")):
            with self.subTest(start):
                self.assertEqual(self.one(start), want)

    def test_own_zone_of_the_file(self):
        head = "BEGIN:VTIMEZONE\nTZID:Customized Time Zone\nBEGIN:STANDARD\nDTSTART:16010101T000000\nTZOFFSETFROM:-0500\nTZOFFSETTO:-0500\nEND:STANDARD\nEND:VTIMEZONE\n"
        self.assertEqual(self.one(";TZID=Customized Time Zone:20261210T100000", head), "2026-12-10T16:00")


class Entries(unittest.TestCase):
    def test_all_day(self):
        E = cf.events(cal("UID:u\nSUMMARY:Urlaub\nDTSTART;VALUE=DATE:20261125\nDTEND;VALUE=DATE:20261203", "UID:f\nSUMMARY:Frei\nDTSTART;VALUE=DATE:20261224"), START, END)
        self.assertEqual([(e["start"], e["end"], e["allday"]) for e in E], [("2026-12-01T00:00", "2026-12-02T00:00", True), ("2026-12-02T00:00", "2026-12-03T00:00", True), ("2026-12-24T00:00", "2026-12-25T00:00", True)])

    def test_details(self):
        e = cf.events(cal(ev(title="A\\, B\\nC", more="LOCATION:Raum 1\\; EG\nCLASS:PRIVATE\nX-MICROSOFT-CDO-BUSYSTATUS:Busy")), START, END)[0]
        self.assertEqual((e["title"], e["loc"], e["private"], e["busy"], e["recurring"], e["kid"]), ("A, B C", "Raum 1; EG", True, "BUSY", False, "i:a"))

    def test_length(self):
        base = "UID:l\nSUMMARY:L\nDTSTART:20261210T100000"
        for more, end in (("", "11:00"), ("\nDURATION:PT45M", "10:45"), ("\nDTEND:20261210T100000", "10:00")):
            self.assertEqual(cf.events(cal(base + more), START, END)[0]["end"], "2026-12-10T" + end)

    def test_same_uid_different_events(self):
        E = cf.events(cal(ev(uid="x", title="Eins"), ev("20261208", uid="x", title="Zwei")), START, END)
        self.assertEqual([(e["title"], e["kid"]) for e in E], [("Eins", "i:x"), ("Zwei", "i:x")])

    def test_damaged_entries_do_not_stop_the_rest(self):
        self.assertEqual(starts(ev(), "UID:k\nSUMMARY:K\nDTSTART:quatsch", "UID:l\nkein Doppelpunkt\nDTSTART:20261209T100000"), ["2026-12-07T10:00", "2026-12-09T10:00"])
        self.assertEqual([e["start"] for e in cf.events(cal(ev(), ev("20261208", uid="b"))[:-40], START, END)][:1], ["2026-12-07T10:00"])
        self.assertEqual(cf.events("", START, END), [])
        self.assertEqual(cf.events("<html>kein Kalender</html>", START, END), [])

    def test_result_is_a_copy(self):
        t = cal(ev())
        cf.events(t, START, END)[0]["cats"] = ["X"]
        self.assertNotIn("cats", cf.events(t, START, END)[0])


class Feeds(unittest.TestCase):
    def test_entry(self):
        t = cal("UID:t\nSUMMARY:Fachtag\nDTSTART;VALUE=DATE:20270110\nDTEND;VALUE=DATE:20270112\nLOCATION:Halle 1\\, Musterstadt\nURL:https://example.org/t\nCATEGORIES:Daten,Netz\nORGANIZER;CN=\"Verband Beispiel\":mailto:a@example.org\nDESCRIPTION:Zeile 1\\nZeile 2",
                ev("20270115", title="Abend"), ev("20270116", uid="w", more="STATUS:CANCELLED"))
        a, b = c.parse_event_feed(t)
        self.assertEqual((a["von"], a["bis"], a["zeit"], a["title"], a["link"], a["cats"], a["veranstalter"], a["desc"]),
                         ("2027-01-10", "2027-01-11", None, "Fachtag", "https://example.org/t", ["Daten", "Netz"], "Verband Beispiel", "Zeile 1 Zeile 2"))
        self.assertIn("Musterstadt", a["ort"])
        self.assertEqual((b["von"], b["bis"], b["zeit"]), ("2027-01-15", "2027-01-15", "10:00–11:00"))

    def test_series_shows_next_date_once(self):
        r = cf.feed_events(cal(ev("20261207", "FREQ=WEEKLY")), dt.date(2027, 1, 5))
        self.assertEqual([x["von"] for x in r], ["2027-01-11"])
        r = cf.feed_events(cal(ev("20261207", "FREQ=WEEKLY;COUNT=2")), dt.date(2027, 1, 5))
        self.assertEqual([x["von"] for x in r], ["2026-12-07"])


class MissingPackage(unittest.TestCase):
    def test_message(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(sys.modules, {"icalendar": None}):
            (Path(d) / "calendar.ics").write_text(cal(ev()), encoding="utf-8")
            events, info = c.load_calendar(Path(d), {"calendar_file": "calendar.ics", "calendar_stale_days": 7}, dt.date(2026, 12, 7))
            self.assertEqual(events, [])
            self.assertLessEqual(len(info["warning"]), 120)
            self.assertIn("Kalender-Baustein fehlt", info["warning"])      # Warnung heißt: Die Datenbank ändert keinen Termin
            with mock.patch("urllib.request.urlopen") as u:
                u.return_value.__enter__.return_value.read.return_value = cal(ev()).encode()
                with self.assertRaises(c.Conflict):
                    einrichtung.caltest("https://example.org/k.ics")
                events, info = c.load_calendar(Path(d), {"calendar_url": "https://example.org/k.ics"}, dt.date(2026, 12, 7))
                self.assertEqual((events, "Kalender-Baustein fehlt" in info["warning"]), ([], True))


if __name__ == "__main__":
    unittest.main()
