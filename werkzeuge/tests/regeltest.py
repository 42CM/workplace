"""Regeln der Aufgabenlogik und des Papierkorbs, ohne Oberfläche und ohne laufende App.

    python werkzeuge/tests/regeltest.py

Jeder Fall ist ein Fehler, der schon einmal aufgetreten ist. Alle Namen sind erfunden.
"""
import contextlib
import datetime as dt
import hashlib
import io
import inspect
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("BRIEFING_DATA", tempfile.mkdtemp(prefix="wp-regeltest-"))
os.environ.setdefault("WORKPLACE_DATA", os.environ["BRIEFING_DATA"])
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import analyse  # noqa: E402
import appearance  # noqa: E402
import analyse  # noqa: E402
import aufgaben  # noqa: E402
import beispiel  # noqa: E402
import bilanz  # noqa: E402
import cockpit as c  # noqa: E402
import consistency  # noqa: E402
import controlling  # noqa: E402
import daten  # noqa: E402
import document_author  # noqa: E402
import einrichtung  # noqa: E402
import einsortieren as es  # noqa: E402
import entries  # noqa: E402
import filing  # noqa: E402
import github_update as gu  # noqa: E402
import hinweis  # noqa: E402
import kern as K  # noqa: E402
import landmarks  # noqa: E402
import mobil  # noqa: E402
import news_summary  # noqa: E402
import neu  # noqa: E402
import offer  # noqa: E402
import plan_ai  # noqa: E402
import privacy  # noqa: E402
import project_log  # noqa: E402
import project_picture  # noqa: E402
import project_plan as pp  # noqa: E402
import project_reports  # noqa: E402
import quellen  # noqa: E402
import quellenvorschlag as qv  # noqa: E402
import server  # noqa: E402
import topics  # noqa: E402
import unterwegs  # noqa: E402
import vorlagen  # noqa: E402
import vorschlag  # noqa: E402
import task_match  # noqa: E402
import tasks  # noqa: E402
import tasks_note  # noqa: E402
import workplace  # noqa: E402

server.ui_refresh_soon = lambda: None          # no page is built in the background, it would load a configuration in the middle of a test

A, B, T = "Projekte/Stadt Musterstadt/Strategie", "Projekte/Landkreis Beispiel/Leitbild", "Tage/2026/2026-12"
CFG = {"app": {}}


class Basis(unittest.TestCase):
    def setUp(self):
        self.pfade = dict(c.PATHS)
        c.PATHS.update(c.WP_PATHS)
        daten.PROJ, daten.DAILY = c.PATHS["projects"], c.PATHS["daily"]       # another test may have loaded a vault with numbered folders
        self.v = Path(tempfile.mkdtemp(prefix="wp-regel-"))
        for d in ("System", "Inbox", "Tage", "Projekte", "Organisationen", "Personen"):
            (self.v / d).mkdir()

    def tearDown(self):
        c.PATHS.clear()
        c.PATHS.update(self.pfade)

    def notiz(self, rel, text):
        p = self.v / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
        return p

    def plan(self):
        return aufgaben.plan(self.v, CFG)


class NoteHighlights(Basis):
    """Card „Aus den letzten Notizen“ and „Ignorieren“ on the overview of a project."""
    def lines(self, *raw, **kw):
        return [(x["mark"], x["text"]) for x in workplace.note_highlights.lines_of(list(raw), **kw)]

    def test_telling_lines_first(self):
        self.assertEqual(self.lines("Wir haben lange gesprochen.", "- Der Pilot wurde beschlossen.", "- [ ] Aufgabe schreiben, beschlossen", "Kaffee war gut wie immer.", "Wer trägt die Kosten?"),
                         [("decision", "Der Pilot wurde beschlossen."), ("open", "Wer trägt die Kosten?")])
        self.assertEqual(self.lines("Der Umfang ist noch nicht entschieden."), [("open", "Der Umfang ist noch nicht entschieden.")])
        self.assertEqual(self.lines("Die Zahlen kommen bis Freitag."), [("date", "Die Zahlen kommen bis Freitag.")])
        self.assertEqual(self.lines("Nur ein ruhiger Satz hier."), [("", "Nur ein ruhiger Satz hier.")])

    def test_headings_count(self):
        self.assertEqual(self.lines("# Titel", "## Kernpunkte", "Es ging um Daten im Amt.", "## Vereinbarungen", "- Jeden Monat ein Bericht.", "## Transkript", "Alles wurde beschlossen, sagt er.", "### 10 Uhr", "Auch das ist beschlossen."),
                         [("", "Es ging um Daten im Amt."), ("decision", "Jeden Monat ein Bericht.")])

    def test_latest_notes_and_foreign_sections(self):
        self.notiz("Projekte/A/Gespräche/2026-01-04 – Runde.md", "---\ntyp: gespraech\n---\n# Runde\n\nDer Start wurde vereinbart.\n")
        sec = lambda d, own, *L: {"date": d, "rel": "Tage/%s.md" % d, "title": "X", "lines": list(L), "own": own}
        notes = [{"date": "2026-01-04", "rel": "Projekte/A/Gespräche/2026-01-04 – Runde.md", "title": "Runde", "kind": "gespraech"}, {"date": "2026-01-05", "rel": "fehlt.md", "title": "Vorbereitung", "kind": "prep"}]
        got = workplace.note_highlights.collect(self.v, [sec("2026-01-03", True, "Eigener Abschnitt am Dritten."), sec("2026-01-05", False, "Ein anderes Thema steht hier.", "Plattform A wartet auf Zahlen."), sec("2026-01-06", False, "Nur ein anderes Thema."),
                                                         sec("2027-01-01", True, "Liegt noch in der Zukunft.")], notes, "2026-01-10", re.compile("Plattform A"))
        self.assertEqual([(x["date"], x["kind"], [y["text"] for y in x["lines"]]) for x in got],
                         [("2026-01-05", "tag", ["Plattform A wartet auf Zahlen."]), ("2026-01-04", "gespraech", ["Der Start wurde vereinbart."]), ("2026-01-03", "tag", ["Eigener Abschnitt am Dritten."])])

    def test_ignored_title_is_exact(self):
        rules = ["jour fixe", "=wochenrunde"]
        self.assertEqual([bool(c.optional_rules(t, rules)) for t in ("Jour fixe Amt", "Wochenrunde", " WOCHENRUNDE ", "Wochenrunde Daten")], [True, True, True, False])

    def test_ignore_and_take_back(self):
        f = self.v / "config.json"
        f.write_text(json.dumps({"vault_path": str(self.v), "app": {"optional_meetings": ["Stammtisch"]}}), encoding="utf-8")
        now = lambda: json.loads(f.read_text(encoding="utf-8"))["app"]["optional_meetings"]
        with mock.patch.object(c, "CONFIG_PATH", f):
            server.event_ignore("Wochenrunde")
            server.event_ignore("wochenrunde")
            self.assertEqual(now(), ["Stammtisch", "=Wochenrunde"])
            server.event_ignore("Wochenrunde", True)
            self.assertEqual(now(), ["Stammtisch"])


class AeltereAufgaben(Basis):
    def test_aeltere_ohne_datum_werden_gezaehlt(self):
        self.notiz("Tage/2026-01-05.md", "# Tag\n\n- [ ] ohne Datum\n- [ ] mit Frist 📅 2026-12-30\n- [x] fertig\n- [ ] weg #archiv\n")
        self.notiz("Tage/2026-12-20.md", "# Tag\n\n- [ ] frisch\n")
        alt, neu = c.load_daily(self.v, dt.date(2026, 12, 22), {"daily_todo_days": 21})
        self.assertEqual(([x["text"] for x in alt["alt"]], [x["text"] for x in alt["todos"]]), (["ohne Datum"], ["mit Frist"]))
        self.assertEqual((neu["alt"], len(neu["todos"])), ([], 1))


class MissingFollowups(unittest.TestCase):
    """Heute: „Notiz zum Termin“ für vergangene Termine ohne Daily Note, mit eigenem Eintrag je Termin."""
    def ev(self, start, **k):
        return {"title": "Gespräch", "start": start, "meeting": True, "recurring": False, **k}

    def test_same_title_and_existing_note(self):
        E = [self.ev("2026-12-30T09:00"), self.ev("2026-12-30T14:00"), self.ev("2026-12-30T16:00", followup="Notiz.md"), self.ev("2026-12-29T09:00", recurring=True)]
        out = c.missing_followups(E, [], dt.date(2027, 1, 1))
        self.assertEqual([(x["date"], [m["start"][11:] for m in x["meetings"]]) for x in out], [("2026-12-30", ["09:00", "14:00"])])

    def test_window_and_daily(self):
        E = [self.ev(f"2026-12-{d}T09:00") for d in ("23", "24", "26", "28")]
        self.assertEqual([x["date"] for x in c.missing_followups(E, [{"date": "2026-12-28"}], dt.date(2026, 12, 31))], ["2026-12-24"])


class Einrichten(unittest.TestCase):
    def setUp(self):
        self.v = Path(tempfile.mkdtemp(prefix="wp-neu-"))

    def test_neuer_und_leerer_ordner_bekommen_den_heutigen_aufbau(self):
        for name, da in (("Noch nicht da", False), ("Leer", True)):
            with self.subTest(name):
                p = self.v / name
                if da:
                    p.mkdir()
                r = einrichtung.scan(str(p))
                self.assertTrue(r["workplace"] and r["neu"])
                p.mkdir(exist_ok=True)
                einrichtung.apply_wp(str(p))
                self.assertTrue(einrichtung.ist_wp(p))
                self.assertFalse(einrichtung.ist_neu(p))

    def test_ordner_mit_eigenem_inhalt_wird_nicht_umgestellt(self):
        (self.v / "Meine Notizen").mkdir()
        self.assertFalse(einrichtung.ist_neu(self.v))
        self.assertNotIn("neu", einrichtung.scan(str(self.v)))
        with self.assertRaises(c.Conflict):
            einrichtung.scan(str(self.v / "a" / "b" / "c"))


class FillingReadsEverything(Basis):
    """2.31.0: „Aus Notizen füllen“ reads all there is about a project and says what it left out. The page „Notizen“ lists the same notes by day."""
    P = "Projekte/Stadt Musterstadt/Datenplattform"
    O = "Projekte/Stadt Musterstadt/Leitbild"

    def setUp(self):
        super().setUp()
        self.last, self.mode = dict(c.LAST), c.WORKPLACE
        c.WORKPLACE = True
        self.notiz(self.P + "/Datenplattform.md", "---\ntyp: projekt\n---\n# Datenplattform\n\nSiehe [[2026-11-02 – Runde]] und [[2026-11-03 – Vertraulich]], dazu [[Stoffsammlung]] und [[Tagebuch]].\n")
        self.notiz(self.O + "/Leitbild.md", "---\ntyp: projekt\n---\n# Leitbild\n")
        self.notiz("Projekte/Stadt Musterstadt/Eigenes/Eigenes.md", "---\ntyp: projekt\nkennzeichen: privat\n---\n# Eigenes\n")
        self.notiz("Projekte/Stadt Musterstadt/Eigenes/Gespräche/2026-11-03 – Vertraulich.md", "---\ntyp: gespraech\n---\nGEHEIM\n")
        self.notiz(self.O + "/Gespräche/2026-11-02 – Runde.md", "---\ntyp: gespraech\n---\nDie Plattform beginnt im Januar.\n")
        self.notiz("Bücher/Stoffsammlung.md", "---\ntyp: notiz\n---\nMATERIAL\n")
        self.notiz("Privates/Tagebuch.md", "---\ntyp: notiz\n---\nGEHEIM\n")
        self.notiz(self.O + "/Gespräche/2026-11-04 – Andere Runde.md", "---\ntyp: gespraech\n---\nANDERES THEMA\n")
        self.notiz("Tage/2026-12-08.md", "---\ntyp: daily\ndatum: 2026-12-08\n---\n# Tag\n\n## [[Leitbild]]\n\nDie Stadt will Ziele für [[Datenplattform]] sehen.\n\n## [[Datenplattform]]\n\nEigener Abschnitt.\n")
        for name in ("Lenkungskreis", "Lenkungskreis (aktualisiert 15.12. 10 Uhr)"):
            p = self.notiz(c.PATHS["cockpit"] + "/Briefings/2026-12/2026-12-16 – %s.md" % name, "---\nprojekt: \"[[Datenplattform]]\"\n---\nVorbereitung %s\n" % name)
            os.utime(p, (1, 2) if "(" in name else (1, 1))
        self.deck("Dokumente/Konzept.pptx", 24)
        self.deck("Dokumente/_Archiv/Konzept alt.pptx", 2)
        (self.v / self.P / "Dokumente/Plan.ppt").write_bytes(b"alt")
        ix = c.LAST["ix"] = daten.Index(self.v, "2026-12-29")
        c.LAST["projects"] = [{"name": i["name"], "title": i["name"], "path": rel, "dir": i["dir"], "is_dir": True} for rel, i in ix.items.items() if i["typ"] == "projekt"]

    def tearDown(self):
        c.LAST.clear()
        c.LAST.update(self.last)
        c.WORKPLACE = self.mode
        super().tearDown()

    def deck(self, rel, n):
        """A presentation with speaker notes, built by hand: the tests do not need a library for it."""
        p, R = self.v / self.P / rel, "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        p.parent.mkdir(parents=True, exist_ok=True)
        rels = lambda L: "<Relationships>%s</Relationships>" % "".join('<Relationship Id="rId%d" Type="%s/%s" Target="%s"/>' % (i, R, k, t) for i, k, t in L)
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("ppt/presentation.xml", '<p:presentation><p:sldIdLst>%s</p:sldIdLst></p:presentation>' % "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + i, i) for i in range(1, n + 1)))
            z.writestr("ppt/_rels/presentation.xml.rels", rels([(i, "slide", "slides/slide%d.xml" % i) for i in range(1, n + 1)]))
            for i in range(1, n + 1):
                body = lambda kind, text: '<p:sp><p:ph type="%s"/><a:p><a:r><a:t>%s</a:t></a:r></a:p></p:sp>' % (kind, text)
                z.writestr("ppt/slides/slide%d.xml" % i, "<p:sld>%s</p:sld>" % body("title", "Schritt %d. %s" % (i, "Text " * 80)))
                z.writestr("ppt/slides/_rels/slide%d.xml.rels" % i, rels([(1, "notesSlide", "../notesSlides/notesSlide%d.xml" % i)]))
                z.writestr("ppt/notesSlides/notesSlide%d.xml" % i, "<p:notes>%s</p:notes>" % body("body", "Gesagt zu %d" % i))

    def test_every_source_is_read_or_named(self):
        L, missed = server.project_fill.gather(self.v, "Datenplattform")
        read, all_ = dict(L), "\n".join(x for _, x in L)
        deck = read["Konzept.pptx"]
        self.assertTrue("Folie 24: Schritt 24." in deck and "Sprechernotiz: Gesagt zu 24" in deck)               # to the last slide, with what is said to it
        self.assertIn("Ältere Fassung: Konzept alt.pptx", read)
        self.assertIn("Die Plattform beginnt im Januar.", all_)                    # linked, but filed with another project
        self.assertIn("Die Stadt will Ziele", all_)                                # a section of another project that names this one
        self.assertIn("aktualisiert 15.12.", all_)
        self.assertEqual(read["Verlinkte Notiz: Stoffsammlung"], "MATERIAL")
        self.assertEqual(sum("Terminvorbereitung" in t for t in read), 1)          # only the latest version
        for other in ("ANDERES THEMA", "GEHEIM"):
            self.assertNotIn(other, all_)
        self.assertEqual(missed, [("Plan.ppt", "Dateiformat nicht lesbar")])

    def test_what_does_not_fit_is_named(self):
        L, missed = server.project_fill.gather(self.v, "Datenplattform", total=3000)
        self.assertLessEqual(sum(len(x) for _, x in L), 3000)
        self.assertIn(("Konzept.pptx", "nur teilweise gelesen"), missed)
        self.assertIn("kein Platz mehr", {why for _, why in missed})

    def test_related_notes_point_to_the_files(self):
        p = workplace.project("Datenplattform")
        self.assertEqual([(n["date"], n["kind"], n["home"]) for n in workplace.related_notes(self.v, p)], [("2026-12-16", "prep", ""), ("2026-11-02", "gespraech", "Leitbild")])
        self.assertEqual([(x["date"], x["own"]) for x in workplace.daily_sections(p)], [("2026-12-08", False), ("2026-12-08", True)])
        self.assertEqual([x["projekt"] for x in c.LAST["ix"].sections], [self.O + "/Leitbild.md", self.P + "/Datenplattform.md"])       # a mention moves nothing


class ProjektNeu(Basis):
    def test_schwierige_namen(self):
        for name, sagt in (("NUL", "gesperrt"), ("con.x", "gesperrt")):
            with self.assertRaisesRegex(c.Conflict, sagt):
                workplace.project_new(self.v, CFG, "Stadt Musterstadt", name)
        self.assertEqual(list((self.v / "Projekte").iterdir()), [])


class Events(Basis):
    """2.7.0: Veranstaltungen stehen in der Datenbank, Veranstaltungen.md ist die Liste zum Nachlesen."""
    def setUp(self):
        super().setUp()
        self.k = K.Kern(self.v, create=True)
        self.E = server.events_posts

    def tearDown(self):
        self.k.close()
        super().tearDown()

    def test_status_of_a_feed_entry_is_kept_once(self):
        ev = {"von": "2027-01-10", "title": "Fachtag Beispiel", "link": "https://beispiel.invalid/1"}
        ids = [self.E.mark_event(self.k, dict(ev, id=""), s) for s in ("dabei", "geplant", "", "dabei")]
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual([(e["title"], e["status"]) for e in self.E.rows(self.k, "event")], [("Fachtag Beispiel", "dabei")])

    def test_same_title_on_another_day_is_another_event(self):
        for day, status in (("2027-01-10", "dabei"), ("2027-01-10", "geplant"), ("2027-02-10", "dabei")):
            self.E.mark_event(self.k, {"id": "", "von": day, "title": "Fachtag Beispiel", "link": ""}, status)
        self.assertEqual([(e["starts_on"], e["status"]) for e in self.E.rows(self.k, "event")], [("2027-01-10", "geplant"), ("2027-02-10", "dabei")])

    def test_own_event_change_delete_undo(self):
        rid = self.E.save(self.k, "event", {"title": "Fachtag", "starts_on": "2027-03"})
        self.E.save(self.k, "event", {"starts_on": "2027-03-04", "ends_on": "2027-03-04"}, rid)
        self.assertEqual([(e["starts_on"], e["ends_on"]) for e in self.E.rows(self.k, "event")], [("2027-03-04", None)])
        for bad in ({"title": " "}, {"ends_on": "2027-03-01"}, {"link": "beispiel"}, {"status": "vielleicht"}, {"starts_on": "bald"}):
            self.assertRaises(self.k.Error, self.E.save, self.k, "event", bad, rid)
        self.E.delete(self.k, "event", rid)
        self.assertEqual(self.E.rows(self.k, "event"), [])
        self.k.undo(self.k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0])
        self.assertEqual([e["title"] for e in self.E.rows(self.k, "event")], ["Fachtag"])


class TextTags(unittest.TestCase):
    def test_running_text_only(self):
        body = "# Tag\n\nTreffen zu #Digitalisierung und #digitalisierung.\n\n## #Kopf\n\n```\n#code\n```\n`#kurz` [x](https://example.org/#anker) #zusage #archiv #2026\n"
        self.assertEqual(c.text_tags(body), ["Digitalisierung"])


class Aufraeumen(Basis):
    def test_ein_projekt_und_daily(self):
        self.notiz(A + "/! Strategie.md", "- [ ] Bericht an den Rat schicken\n")
        self.notiz(T + "/2026-12-20.md", "- [ ] Bericht an den Rat schicken\n")
        g = self.plan()["groups"]
        self.assertEqual([(x["home"]["kind"], [r["kind"] for r in x["refs"]]) for x in g], [("haupt", ["daily"])])

    def test_zwei_projekte_bleiben_getrennt(self):
        for p, n in ((A, "Strategie"), (B, "Leitbild")):
            self.notiz("%s/! %s.md" % (p, n), "- [ ] Bericht an den Rat schicken\n")
        self.notiz(T + "/2026-12-20.md", "- [ ] Bericht an den Rat schicken\n")
        self.assertEqual(self.plan()["groups"], [])

    def test_verschiedene_fristen(self):
        self.notiz(A + "/! Strategie.md", "- [ ] Monatsbericht schreiben 📅 2026-12-31\n- [ ] Monatsbericht schreiben 📅 2027-01-31\n- [ ] Monatsbericht schreiben\n")
        self.assertEqual(self.plan()["groups"], [])

    def test_frueher_erledigt_ist_nicht_heute_erledigt(self):
        self.notiz(A + "/! Strategie.md", "- [x] Monatsbericht schreiben ✅ 2026-09-30\n")
        self.notiz(T + "/2026-12-20.md", "- [ ] Monatsbericht schreiben\n")
        self.assertEqual(self.plan()["groups"], [])

    def test_danach_erledigt(self):
        self.notiz(A + "/! Strategie.md", "- [x] Monatsbericht schreiben ✅ 2026-12-21\n")
        self.notiz(T + "/2026-12-20.md", "- [ ] Monatsbericht schreiben\n")
        self.assertEqual([x["done"] for x in self.plan()["groups"]], [True])

    def test_juengste_daily_ist_heimat(self):
        self.notiz(T + "/2026-12-01.md", "- [ ] Drucker in der Beispielstraße abholen\n")
        self.notiz(T + "/2026-12-20.md", "- [ ] Drucker in der Beispielstraße abholen\n")
        self.assertIn("2026-12-20", self.plan()["groups"][0]["home"]["path"])

    def test_unteraufgaben_verschiedener_oberpunkte(self):
        self.notiz(A + "/! Strategie.md", "- [ ] Workshop eins vorbereiten\n  - [ ] Einladung verschicken\n- [ ] Workshop zwei vorbereiten\n  - [ ] Einladung verschicken\n")
        self.assertEqual(self.plan()["groups"], [])

    def test_gleiche_id_verschiedene_projekte(self):
        self.notiz(A + "/! Strategie.md", "- [ ] Bericht an den Rat schicken 🆔 A-7\n")
        self.notiz(B + "/! Leitbild.md", "- [ ] Bericht an den Rat schicken 🆔 A-7\n")
        p = self.plan()
        self.assertEqual((p["groups"], p["kollision"]), ([], 1))


    def getrennt(self, **notizen):
        for rel, text in notizen.items():
            self.notiz({"p": A + "/! Strategie.md", "g": A + "/Gespräche/2026-12-19 Runde.md", "d": T + "/2026-12-20.md", "d2": T + "/2026-12-19.md",
                        "morgen": "Tage/2099/2099-01/2099-01-05.md"}[rel], text)
        self.assertEqual(self.plan()["groups"], [])

    def test_oberpunkte_ohne_kaestchen(self):
        self.getrennt(p="- Workshop Nord\n  - [ ] Einladung verschicken\n- Workshop Süd\n  - [ ] Einladung verschicken\n")

    def test_zwei_ueberschriften(self):
        self.getrennt(p="## Los Nord\n- [ ] Angebot einholen\n## Los Süd\n- [ ] Angebot einholen\n")

    def test_kapitel_und_zwischentitel(self):
        for n, s in (("# Nord\n## Offen", "# Süd\n## Offen"), ("**Nord**", "**Süd**"), ("Los Nord:", "Los Süd:"), ("- Nord\n  - Mail", "- Süd\n  - Mail")):
            e = "    " if n.startswith("-") else ""
            self.getrennt(p="%s\n%s- [ ] Angebot einholen\n%s\n%s- [ ] Angebot einholen\n" % (n, e, s, e))

    def test_geparkt_und_offen(self):
        self.getrennt(p="- [ ] Bericht an den Rat schicken #hold\n", d="- [ ] Bericht an den Rat schicken\n")

    def test_oberaufgaben_in_zwei_notizen(self):
        self.getrennt(d="- [ ] Workshop Nord\n  - [ ] Einladung verschicken\n", d2="- [ ] Workshop Süd\n  - [ ] Einladung verschicken\n")

    def test_schlagwort_geplanter_tag_zeichen_verweis(self):
        for x, y in (("Bericht abstimmen #musterstadt", "Bericht abstimmen #beispielkreis"), ("Bericht abstimmen ⏳ 2027-01-05", "Bericht abstimmen ⏳ 2027-02-05"),
                     ("Kurs für C++ planen", "Kurs für C# planen"), ("Budget um +5 % ändern", "Budget um -5 % ändern"),
                     ("[[2026-01 Termin|Protokoll]] prüfen", "[[2026-02 Termin|Protokoll]] prüfen")):
            self.getrennt(p="- [ ] %s\n" % x, d="- [ ] %s\n" % y)

    def test_schnelle_folgeaenderung_gleicher_laenge(self):
        for i in range(300):
            p = self.notiz(T + "/2026-12-20.md", "Stand %03d\n" % i)
            self.assertEqual(c.read(p), "Stand %03d\n" % i)

    def test_pausiertes_projekt(self):
        self.getrennt(p="---\ntyp: projekt\nphase: pausiert\n---\n- [ ] Bericht an den Rat schicken\n", d="- [ ] Bericht an den Rat schicken\n")

    def test_kuenftige_daily(self):
        self.getrennt(d="- [ ] Drucker in der Beispielstraße abholen\n", morgen="- [ ] Drucker in der Beispielstraße abholen\n")

    def test_gleiche_id_drei_fristen(self):
        self.getrennt(p="- [ ] Bericht schreiben 🆔 A-7\n", d="- [ ] Bericht schreiben 📅 2026-12-31 🆔 A-7\n", d2="- [ ] Bericht schreiben 📅 2027-01-31 🆔 A-7\n")

    def test_heimat_mit_fremder_id(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] Bericht an den Rat schicken 🆔 A-7\n- [ ] Angebot für den Druck einholen 🆔 A-7\n")
        t = self.notiz(T + "/2026-12-20.md", "- [ ] Angebot für den Druck einholen 📅 2026-12-31\n")
        aufgaben.apply(self.v, CFG, lambda t, raw: "A-90", lambda tid, raw: None)
        self.assertEqual(p.read_text("utf-8").split("\n")[:2], ["- [ ] Bericht an den Rat schicken 🆔 A-7", "- [ ] Angebot für den Druck einholen 📅 2026-12-31 🆔 A-90"])
        self.assertIn("🆔 A-90", t.read_text("utf-8"))

    def test_umbenannter_ordner(self):
        self.notiz(A + "/Alter Name.md", "---\ntyp: projekt\n---\n- [ ] Bericht an den Rat schicken\n")
        self.assertEqual(c.main_note(self.v / A).name, "Alter Name.md")
        self.assertEqual(self.plan()["offen"], 1)


class Aendern(Basis):
    def test_text_behaelt_verweise(self):
        raw = "- [ ] **Antwort** von [[Personen/Erika Musterfrau|Erika Musterfrau]] einholen #hold ➕ 2026-12-01 📅 2026-12-24 🆔 A-3"
        p = self.notiz(A + "/! Strategie.md", raw + "\n")
        workplace.task_edit(self.v, CFG, A + "/! Strategie.md", 1, raw, "Antwort von Erika Musterfrau einholen, schriftlich", "2026-12-24")
        t = p.read_text("utf-8")
        for x in ("**Antwort**", "[[Personen/Erika Musterfrau|Erika Musterfrau]]", "schriftlich", "#hold", "➕ 2026-12-01", "📅 2026-12-24", "🆔 A-3"):
            self.assertIn(x, t)

    def test_oberpunkt_loeschen(self):
        z = ["- [ ] Vorher", "- [ ] Oberpunkt", "  - [ ] Unterpunkt", "    - Notiz dazu", "- [ ] Nachher"]
        p = self.notiz(A + "/! Strategie.md", "\n".join(z) + "\n")
        workplace.task_delete(self.v, CFG, A + "/! Strategie.md", 2, z[1])
        self.assertEqual(p.read_text("utf-8").split("\n")[:4], ["- [ ] Vorher", "- [ ] Unterpunkt", "  - Notiz dazu", "- [ ] Nachher"])

    def test_loeschen_zurueck_trotz_anderer_aenderung(self):
        z = ["# Aufgaben", "- [ ] Erste Sache", "- [ ] Zweite Sache", "- [ ] Dritte Sache", ""]
        p = self.notiz(A + "/! Strategie.md", "\r\n".join(z))
        r = workplace.task_delete(self.v, CFG, A + "/! Strategie.md", 3, z[2])
        p.write_bytes(p.read_bytes().replace("- [ ] Erste".encode(), "- [x] Erste".encode()))
        res = neu.trash_undo(self.v, CFG, r["trash"])
        self.assertEqual(res["restored"], 1)
        self.assertEqual(p.read_bytes().decode("utf-8"), "\r\n".join(z).replace("- [ ] Erste", "- [x] Erste"))

    def test_papierkorb_name_mit_punkten(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] Erste Sache\n")
        r = quellen._edit(self.v, CFG, A + "/! Strategie.md", "Notiz bearbeitet: Und dann .. weiter", lambda l: ["neu"])
        self.assertEqual(neu.trash_undo(self.v, CFG, r["trash"])["restored"], 1)
        self.assertEqual(p.read_text("utf-8"), "- [ ] Erste Sache\n")


class Zurueck(Basis):
    REL = A + "/! Strategie.md"

    def aendern(self, text, fn):
        p = self.notiz(self.REL, text)
        return p, quellen._edit(self.v, CFG, self.REL, "Test", fn)["trash"]

    def abgelehnt(self, trash):
        with self.assertRaises(c.Conflict):
            neu.trash_undo(self.v, CFG, trash)

    def test_verschobene_notiz_entsteht_nicht_neu(self):
        p, t = self.aendern("- [ ] Eins\n- [ ] Zwei\n", lambda L: L[1:])
        p.parent.rename(p.parent.with_name("Strategie neu"))
        self.abgelehnt(t)
        self.assertFalse(p.exists())

    def test_falsche_reihenfolge(self):
        p, t = self.aendern("a\nb\nc\nd\ne\n", lambda L: [x for x in L if x != "b"])
        quellen._edit(self.v, CFG, self.REL, "Test", lambda L: [x for x in L if x != "c"])
        self.abgelehnt(t)

    def test_nachbar_abgehakt_und_doppelt(self):
        p, t = self.aendern("## Nord\n- [ ] Angebot\n- [ ] Vertrag\n\n## Süd\n- [ ] Angebot\n", lambda L: [x for x in L if x != "- [ ] Vertrag"])
        p.write_text(p.read_text("utf-8").replace("- [ ] Angebot", "- [x] Angebot ✅ 2026-12-22", 1), "utf-8")
        neu.trash_undo(self.v, CFG, t)
        self.assertEqual(p.read_text("utf-8"), "## Nord\n- [x] Angebot ✅ 2026-12-22\n- [ ] Vertrag\n\n## Süd\n- [ ] Angebot\n")

    def test_fremde_gleiche_zeile_bleibt(self):
        p, t = self.aendern("## Nord\n- [ ] Alt\n## Süd\n- [ ] Neu\n", lambda L: ["- [ ] Neu" if x == "- [ ] Alt" else x for x in L])
        p.write_text("## Nord\n## Süd\n- [ ] Neu\n", "utf-8")
        self.abgelehnt(t)

    def test_unterpunkte_dazugekommen(self):
        p, t = self.aendern("- [ ] Eins\n- [ ] Zwei\n- [ ] Drei\n", lambda L: [x for x in L if x != "- [ ] Zwei"])
        p.write_text("- [ ] Eins\n  - [ ] Unterpunkt\n- [ ] Drei\n", "utf-8")
        self.abgelehnt(t)


    def test_nachbar_verschoben_oder_dazugekommen(self):
        p, t = self.aendern("- [ ] Eins\n- [ ] Zwei\n- [ ] Drei\n", lambda L: [x for x in L if x != "- [ ] Zwei"])
        p.write_text("- [ ] Eins ⏳ 2026-12-28\n- [ ] Drei 📅 2026-12-31 #hold\n", "utf-8")
        neu.trash_undo(self.v, CFG, t)
        self.assertEqual(p.read_text("utf-8").split("\n")[1], "- [ ] Zwei")
        p, t = self.aendern("- [ ] Eins\n- [ ] Zwei\n", lambda L: [x for x in L if x != "- [ ] Zwei"])
        p.write_text("- [ ] Eins\n- [ ] Neu dazu\n", "utf-8")
        neu.trash_undo(self.v, CFG, t)
        self.assertEqual(p.read_text("utf-8"), "- [ ] Eins\n- [ ] Zwei\n- [ ] Neu dazu\n")

    def test_sammelaktion_mit_verschobener_notiz(self):
        heute = dt.date(2026, 12, 22)
        self.notiz(self.REL, "- [ ] Eins\n")
        q = self.notiz(B + "/! Leitbild.md", "- [ ] Zwei\n")
        r = neu.bulk(self.v, CFG, "done", [{"path": self.REL, "line": 1, "raw": "- [ ] Eins"}, {"path": B + "/! Leitbild.md", "line": 1, "raw": "- [ ] Zwei"}], heute)
        q.rename(q.with_name("Anders.md"))
        x = neu.trash_undo(self.v, CFG, r["trash"])
        self.assertEqual((x["restored"], len(x["skipped"])), (1, 1))


class Sicherungen(Basis):
    def plan_fuer(self, *stuecke, gb=0, kaputt=()):
        import zipfile
        d = self.v / "Sich"
        d.mkdir()
        for tage, kb in stuecke:
            t = dt.datetime.now() - dt.timedelta(days=tage)
            f = d / ("%s Sicherung %s.zip" % (self.v.name, t.strftime("%Y-%m-%d %H-%M-%S")))
            if tage in kaputt:
                f.write_bytes(b"x" * kb * 1000)
            else:
                with zipfile.ZipFile(f, "w") as z:
                    z.writestr("a", b"x" * kb * 1000)
        r = server.backup_clean_plan({"vault_path": str(self.v), "app": dict(server.APP_DEFAULTS, backup_dir=str(d), backup_keep_full=30, backup_keep_min=2, backup_max_gb=gb)})
        heute = dt.date.today()
        return sorted((heute - dt.date.fromisoformat(x["datum"][:10])).days for x in r["files"])

    def test_zwei_kleine_verdraengen_die_guten_nicht(self):
        self.assertEqual(self.plan_fuer((1, 5), (2, 5), (60, 100), (70, 100), (80, 100)), [80])

    def test_alte_ausreisserin_verdraengt_nichts(self):
        self.assertEqual(self.plan_fuer((1, 40), (2, 40), (3, 40), (4, 40), (200, 100)), [200])

    def test_beschaedigte_zaehlt_nicht(self):
        self.assertEqual(self.plan_fuer((1, 100), (40, 100), (60, 100), (80, 100), kaputt=(40,)), [40, 80])


class Kontakte(unittest.TestCase):
    """Eine Person ist der Bezugspunkt und kann zu mehreren Organisationen gehören (ab 2.0.89)."""
    def setUp(self):
        self.v = Path(tempfile.mkdtemp(prefix="wp-kontakte-"))
        for d in ("Organisationen", "Personen", "Projekte", "System"):
            (self.v / d).mkdir()
        self.k = K.Kern(self.v, create=True)
        for n in ("Stadt Musterstadt", "Stadtwerke Beispiel", "Verband Muster"):
            self.k.save("organisation", {"name": n, "art": "kunde"})
        self.p = self.k.save("person", {"name": "Alex Beispiel", "organisation": "Stadt Musterstadt", "funktion": "Amtsleitung", "notiz": "Alter Text"})
        self.k.mirror(trash=self.weg)
        self.alt = c.WORKPLACE
        c.WORKPLACE = True

    def tearDown(self):
        c.WORKPLACE = self.alt
        self.k.close()

    def weg(self, rel, why):
        (self.v / rel).unlink()

    def karte(self, name, **f):
        return workplace.wp_person_save(self.v, CFG, name, f)

    def sicht(self):
        return self.k.view("person", self.k.get("person", self.p))

    def test_former_employer_stays_with_its_last_day(self):
        self.k.db.execute("UPDATE person SET erstellt = '2026-01-05T09:00:00'")
        self.k.db.execute("UPDATE zugehoerig SET starts_on = '2026-01-05'")
        self.k.save("person", {"organisation": "Stadtwerke Beispiel", "funktion": "Vorstand"}, self.p)
        today = dt.date.today().isoformat()
        F = self.k.former_of(self.p)
        self.assertEqual([(x["organisation"], x["funktion"], x["starts_on"], x["ends_on"]) for x in F], [("Stadt Musterstadt", "Amtsleitung", "2026-01-05", today)])
        self.assertEqual((self.sicht()["organisation"], self.k.users("organisation", self.k.find("Stadt Musterstadt")[1]["id"])), ("Stadtwerke Beispiel", []))
        self.k.former_remove(self.p, F[0]["id"])
        self.assertEqual(self.k.former_of(self.p), [])
        self.k.undo(self.k.protokoll(1)[0]["nr"])
        self.assertEqual(len(self.k.former_of(self.p)), 1)

    def test_data_of_a_person_deleted_for_good(self):
        """GDPR: no table holds the name or the address any more, only the entry without a name stays, and it cannot come back."""
        k = self.k
        k.save("person", {"alias": ["Alexander Beispiel"], "email": "alex@example.org", "telefon": "Durchwahl Beispiel"}, self.p)
        k.save("person", {"name": "Alexx Beispiel", "organisation": "Stadt Musterstadt"})
        k.zusammenfuehren("Alexx Beispiel", "Alex Beispiel")
        pid = k.save("projekt", {"name": "Projekt Beispiel", "kunde": "Stadt Musterstadt", "beteiligte": ["Alex Beispiel"]})
        pp.save(k, pid, "log_entry", {"kind": "decision", "text": "Alex Beispiel übernimmt die Leitung"})
        k.save("projekt", {"name": "Projekt Zweites", "kunde": "Stadt Musterstadt"})
        pack = pp.save(k, pid, "work_package", {"name": "Analyse", "responsible_id": "Alex Beispiel"})
        with self.assertRaisesRegex(K.KernFehler, "noch für offene Arbeitspakete"):
            privacy.forget(k, self.p)
        pp.save(k, pid, "work_package", {"responsible_id": ""}, pack)
        got = privacy.forget(k, self.p)
        k.mirror(trash=self.weg)
        dump = "\n".join(k.db.iterdump())
        for w in ("Alex Beispiel", "Alexander", "Alexx", "alex@example.org", "Durchwahl Beispiel", "Alter Text"):
            self.assertFalse(w in dump, w)
        self.assertRegex(got["new"], r"^Gelöschte Person \d+$")
        self.assertIn(got["new"] + " übernimmt die Leitung", dump)
        self.assertIsNone(k.find("Alex Beispiel")[1])
        with self.assertRaisesRegex(K.KernFehler, "nicht zurückholen"):
            k.restore("person", self.p)
        self.assertFalse(k.protokoll(1)[0]["geht"])
        self.assertEqual((k.db.execute("PRAGMA foreign_key_check").fetchall(), k.db.execute("PRAGMA integrity_check").fetchone()[0]), ([], "ok"))

    def test_deleting_a_person_leaves_everybody_else_alone(self):
        """A surname, a central number or an info@ address belongs to others as well: only what means this person alone is replaced."""
        k, both = self.k, {"email": "info@example.org", "telefon": "Zentrale 00 11"}
        k.save("organisation", dict(both, name="Mustermann GmbH", art="kunde"))
        k.save("person", dict(both, name="Alex Mustermann"))
        k.save("person", {"name": "Kim Mustermann-Beispiel", "email": "b-kim@example.org"})
        rid = k.save("person", dict(both, name="Kim Mustermann", alias=["Mustermann", "K. Mustermann"]))
        pid = k.save("projekt", {"name": "Coaching Kim Mustermann", "kunde": "Mustermann GmbH", "beteiligte": ["Kim Mustermann"]})
        note = pp.save(k, pid, "log_entry", {"kind": "decision", "text": "Kim Mustermann und K. Mustermann klären es mit Kim Mustermann-Beispiel und Mustermann, Anruf Zentrale 00 11"})
        got = privacy.forget(k, rid)
        for typ, name in (("organisation", "Mustermann GmbH"), ("person", "Alex Mustermann")):
            r = k.find(name, typ)[1]
            self.assertEqual((r["name"], r["email"], r["telefon"]), (name, both["email"], both["telefon"]))
        self.assertEqual(k.find("Kim Mustermann-Beispiel", "person")[1]["email"], "b-kim@example.org")
        self.assertEqual(k.get("projekt", pid)["name"], "Coaching Kim Mustermann")       # the name of a folder
        text = k.db.execute("SELECT text FROM log_entry WHERE id = ?", (note if isinstance(note, str) else note["id"],)).fetchone()[0]
        self.assertEqual(text, "{0} und {0} klären es mit Kim Mustermann-Beispiel und Mustermann, Anruf Zentrale 00 11".format(got["new"]))
        self.assertEqual(got["unsure"], ["Mustermann"])
        self.assertGreater(got["places"], 0)
        self.assertEqual(got["kept"], ["Coaching Kim Mustermann"])
        self.assertEqual(privacy.replace(got["find"], got["new"], {"a": ["Mustermann GmbH", "Frage an Kim Mustermann"]}), {"a": ["Mustermann GmbH", "Frage an " + got["new"]]})

    def test_project_with_booked_hours_stays(self):
        pid = self.k.save("projekt", {"name": "Projekt Beispiel", "kunde": "Stadt Musterstadt"})
        pack = pp.save(self.k, pid, "work_package", {"name": "Analyse"})
        t = pp.save(self.k, pid, "time_entry", {"package_id": pack, "worked_on": "2026-12-01", "minutes": 60})
        with self.assertRaisesRegex(K.KernFehler, "gebuchte Stunden.*Abgeschlossen"):
            self.k.delete("projekt", pid)
        pp.remove(self.k, pid, "time_entry", t)
        self.k.delete("projekt", pid)

    def test_new_client_of_a_project_stands_in_the_log(self):
        pid = self.k.save("projekt", {"name": "Projekt Beispiel", "kunde": "Stadt Musterstadt"})
        self.k.save("projekt", {"kunde": "Stadtwerke Beispiel"}, pid)
        x = next(x for x in project_log.rows(self.k, pid) if x["changes"])
        self.assertEqual((x["changes"][0][:3], x["at"][:10]), (["Kunde", "Stadt Musterstadt", "Stadtwerke Beispiel"], dt.date.today().isoformat()))

    def test_viele_beteiligte_rolle_bleibt(self):
        namen = ["Person%02d Beispiel" % i for i in range(25)]
        for n in namen:
            self.k.save("person", {"name": n})
        j = self.k.save("projekt", {"name": "Datenplattform", "kunde": "Stadt Musterstadt", "phase": "Beauftragt", "beteiligte": namen[:3]})
        self.k.rolle("Datenplattform", namen[1], "Leitung Technik")
        self.k.save("projekt", {"beteiligte": namen}, j)
        self.assertEqual(self.k.view("projekt", self.k.get("projekt", j))["beteiligte"], namen)
        rollen = lambda: [r[0] for r in self.k.db.execute("SELECT role FROM team_member WHERE projekt_id = ? AND role <> ''", (j,))]
        self.assertEqual(rollen(), ["Leitung Technik"])
        self.k.save("projekt", {"beteiligte": [n for n in namen if n != namen[1]]}, j)
        self.assertEqual(rollen(), [])

    def test_beteiligte_neu_anlegen_und_reihenfolge(self):
        self.assertEqual(server.personen_anlegen(self.k, ["Alex Beispiel", "Kim Neu", "Kim Neu", ""]), ["Kim Neu"])
        server.nicht_ueberholt({"beteiligte": ["Alex Beispiel", "Kim Neu"]}, {"beteiligte": ["Kim Neu", "Alex Beispiel"]}, {"beteiligte": ["Alex Beispiel"]})
        with self.assertRaises(c.Conflict):
            server.nicht_ueberholt({"beteiligte": ["Alex Beispiel", "Kim Neu"]}, {"beteiligte": ["Alex Beispiel"]}, {"beteiligte": []})

    def test_vorschlaege_fuer_beteiligte(self):
        kim, eva = self.k.save("person", {"name": "Kim Termin"}), self.k.save("person", {"name": "Eva Ehemalig", "organisation": "Stadt Musterstadt", "status": "ehemalig"})
        j = self.k.save("projekt", {"name": "Datenplattform", "kunde": "Stadt Musterstadt", "phase": "Beauftragt"})
        for d in ("2026-12-01", "2026-12-08"):
            self.k.save("termin", {"titel": "Runde " + d, "beginn": d + "T10:00", "projekt": "Datenplattform", "teilnehmende": "Kim Termin; Eva Ehemalig"})
        alle = lambda t: [dict(self.k.view(t, r), id=r["id"]) for r in self.k.rows(t)]
        self.assertEqual(server.beteiligte_vorschlag(self.k, alle("person"), alle("projekt"))[j], [{"name": "Kim Termin", "grund": "in 2 Terminen"}, {"name": "Alex Beispiel", "grund": "beim Kunden"}])
        self.k.save("projekt", {"beteiligte": "Kim Termin"}, j)
        self.assertEqual([x["name"] for x in server.beteiligte_vorschlag(self.k, alle("person"), alle("projekt"))[j]], ["Alex Beispiel"])

    def test_zweite_organisation_kommt_dazu(self):
        vorher = self.k._snapshot("person", self.p)
        self.k.zuordnen("Alex Beispiel", "Stadtwerke Beispiel", "Aufsichtsrat")
        s = self.sicht()
        self.assertEqual((s["organisation"], s["funktion"], s["weitere"]), ("Stadt Musterstadt", "Amtsleitung", ["Stadtwerke Beispiel: Aufsichtsrat"]))
        self.k.undo(self.k.protokoll(1)[0]["nr"])
        nachher = self.k._snapshot("person", self.p)
        self.assertEqual({a: b for a, b in vorher.items() if a != "geaendert"}, {a: b for a, b in nachher.items() if a != "geaendert"})

    def test_hauptorganisation_loesen_laesst_die_weitere_nachruecken(self):
        self.k.zuordnen("Alex Beispiel", "Stadtwerke Beispiel", "Aufsichtsrat")
        self.k.zuordnen("Alex Beispiel", "Stadt Musterstadt", add=False)
        s = self.sicht()
        self.assertEqual((s["organisation"], s["funktion"], s["weitere"]), ("Stadtwerke Beispiel", "Aufsichtsrat", []))

    def test_organisation_mit_weiterer_person_nicht_loeschbar(self):
        self.k.zuordnen("Alex Beispiel", "Verband Muster")
        with self.assertRaises(K.KernFehler):
            self.k.delete("organisation", self.k.find("Verband Muster")[1]["id"])

    def test_seite_der_organisation_zeigt_die_funktion_dort(self):
        self.k.zuordnen("Alex Beispiel", "Stadtwerke Beispiel", "Aufsichtsrat")
        self.k.mirror(trash=self.weg)
        ix = daten.Index(self.v)
        f = {o: [(p["name"], p["funktion"]) for p in ix.org_view("Organisationen/%s.md" % o)["personen"]] for o in ("Stadt Musterstadt", "Stadtwerke Beispiel", "Verband Muster")}
        self.assertEqual(f, {"Stadt Musterstadt": [("Alex Beispiel", "Amtsleitung")], "Stadtwerke Beispiel": [("Alex Beispiel", "Aufsichtsrat")], "Verband Muster": []})

    def test_name_aendern_haelt_alte_verweise(self):
        r = self.karte("Alex Beispiel", neuer_name="Alex Muster-Beispiel", alias=[])
        self.assertEqual((r["name"], r["alt"]), ("Alex Muster-Beispiel", "Alex Beispiel"))
        self.assertTrue((self.v / "Personen/Alex Muster-Beispiel.md").is_file())
        self.assertFalse((self.v / "Personen/Alex Beispiel.md").exists())
        self.assertEqual(daten.Index(self.v).find("[[Alex Beispiel]]", "person")["name"], "Alex Muster-Beispiel")

    def test_name_schon_vergeben(self):
        self.k.save("person", {"name": "Erika Musterfrau"})
        with self.assertRaises(c.Conflict):
            self.karte("Alex Beispiel", neuer_name="Erika Musterfrau")

    def test_text_aus_obsidian_geht_nicht_verloren(self):
        f = self.v / "Personen/Alex Beispiel.md"
        f.write_text(f.read_text(encoding="utf-8").replace("Alter Text", "Alter Text\nNeu aus Obsidian"), encoding="utf-8")
        with self.assertRaises(c.Conflict):       # Karte war mit dem alten Text offen
            self.karte("Alex Beispiel", notiz="Aus der App", notiz_alt="Alter Text")
        self.karte("Alex Beispiel", funktion="Dezernat", notiz="Alter Text", notiz_alt="Alter Text")      # Notiz unberührt: anderes Feld geht
        self.assertEqual((self.sicht()["notiz"], self.sicht()["funktion"]), ("Alter Text\nNeu aus Obsidian", "Dezernat"))
        self.karte("Alex Beispiel", notiz="Beides", notiz_alt="Alter Text\nNeu aus Obsidian")
        self.assertEqual(self.sicht()["notiz"], "Beides")

    def test_text_aus_obsidian_mit_jedem_zeilenende(self):
        f = self.v / "Personen/Alex Beispiel.md"
        for nl, bom in (("\n", b""), ("\r\n", b""), ("\r\n", b"\xef\xbb\xbf")):
            with self.subTest(nl=nl, bom=bom):
                t = K.read_text(f).replace("\r\n", "\n").rstrip("\n") + "\nSatz %r %d\n" % (nl, len(bom))
                f.write_bytes(bom + t.replace("\n", nl).encode("utf-8"))
                weg = []
                self.k.mirror(trash=lambda rel, label: weg.append(rel))
                self.assertIn("Satz %r %d" % (nl, len(bom)), self.sicht()["notiz"])
                self.assertIn("Satz %r %d" % (nl, len(bom)), K.read_text(f))
                self.assertEqual(weg, [])

    def test_abgleich_schreibt_ueberall_dasselbe_zeilenende(self):
        self.karte("Alex Beispiel", funktion="Dezernat")
        self.assertNotIn(b"\r", (self.v / "Personen/Alex Beispiel.md").read_bytes())

    def test_projektdatei_umbenannt_ordner_heisst_noch_wie_vorher(self):
        p = self.k.save("projekt", {"name": "Neuer Name", "kunde": "Stadt Musterstadt", "notiz_pfad": "Projekte/Stadt Musterstadt/Alter Name/Neuer Name.md"})
        self.assertEqual(self.k.project_frontmatter(p).get("projektname"), 'projektname: "Neuer Name"')
        self.k.save("projekt", {"notiz_pfad": "Projekte/Stadt Musterstadt/Neuer Name/Neuer Name.md"}, p)
        self.assertNotIn("projektname", self.k.project_frontmatter(p))

    def test_umlaut_aus_dem_mac(self):
        import unicodedata
        mac = unicodedata.normalize("NFD", "Jörg Müller")
        self.k.save("person", {"name": "Jörg Müller"})
        self.assertEqual(self.k.find(mac, "person")[1]["name"], "Jörg Müller")
        with self.assertRaises(K.KernFehler):
            self.k.save("person", {"name": mac})

    def test_altes_fenster_dreht_umbenennung_nicht_zurueck(self):
        self.k.save("person", {"name": "Kim Muster", "telefon": "1"})
        alt = {"telefon": "1", "email": "", "status": "aktiv", "alias": []}
        def sichern(name, neu_, telefon, vorher=alt):
            _, hit = self.k.find(name, "person")
            return workplace._karte_speichern(self.k, "person", hit, {"telefon": telefon, "email": "", "status": "aktiv", "alias": []},
                                              {"neuer_name": neu_, "vorher": vorher, "bisher": name})
        sichern("Kim Muster", "Kim Beispiel", "1")
        r = sichern("Kim Muster", "Kim Muster", "2")          # zweites Fenster, noch mit dem alten Namen offen
        self.assertEqual(r["name"], "Kim Beispiel")
        with self.assertRaises(c.Conflict):
            sichern("Kim Beispiel", "Kim Beispiel", "3")      # Telefon steht inzwischen auf 2
        self.assertEqual(self.k.view("person", self.k.find("Kim Beispiel", "person")[1])["telefon"], "2")

    def test_maske_ueberschreibt_keine_neuere_aenderung(self):
        server.nicht_ueberholt({"notiz": "A", "telefon": "1"}, {"telefon": "1"}, {"telefon": "2"})
        server.nicht_ueberholt({"beteiligte": ["X Y", "Z W"]}, {"beteiligte": "X Y; Z W"}, {"beteiligte": ""})
        with self.assertRaises(c.Conflict):
            server.nicht_ueberholt({"notiz": "aus Fenster A"}, {"notiz": ""}, {"notiz": "aus Fenster B"})

    def test_csv_hin_und_zurueck(self):
        self.k.zuordnen("Alex Beispiel", "Stadtwerke Beispiel", "Aufsichtsrat")
        r = self.k.import_csv("person", self.k.export_csv("person"), True)
        self.assertEqual((r["gleich"], r["geaendert"], r["fehler"]), (1, 0, []))


class Karten(Basis):
    """Was auf der Kontaktkarte als letzter Kontakt zählt (ab 2.0.89)."""
    def test_diktat_zu_einer_organisation_zaehlt_als_kontakt(self):
        heute = dt.date.today()
        self.notiz("Organisationen/Stadt Musterstadt.md", "---\ntyp: organisation\nart: kunde\n---\n# Stadt Musterstadt\n")
        self.notiz("Personen/Alex Beispiel.md", "---\ntyp: person\norganisation: \"[[Organisationen/Stadt Musterstadt|Stadt Musterstadt]]\"\ntelefon: 0123\n---\n# Alex Beispiel\n")
        self.notiz("Tage/%s/%s/%s.md" % (heute.strftime("%Y"), heute.strftime("%Y-%m"), heute.isoformat()),
                   "---\ntyp: daily\ndatum: %s\n---\n# Tag\n\n## Diktat 09:00 · Kontakt Stadt Musterstadt\n\nKontakt: [[Organisationen/Stadt Musterstadt|Stadt Musterstadt]]\n\nNeuer Ansprechpartner ab Januar.\n" % heute.isoformat())
        ix = daten.Index(self.v)
        o = ix.org_view("Organisationen/Stadt Musterstadt.md")
        self.assertEqual(o["letzter"], heute.isoformat())
        self.assertTrue(any("Neuer Ansprechpartner" in str(a["text"]) for a in o["abschnitte"]))
        self.assertEqual(ix.people()[0]["telefon"], "0123")


class ClientContact(Basis):
    """Letzter Kontakt mit einem Kunden: eine Berechnung (daten.Index.org_letzter), die Handy-App und der Tageshinweis nur anzeigen."""
    TODAY = "2026-12-31"

    def setUp(self):
        super().setUp()
        for name, art in (("Stadt Musterstadt", "kunde"), ("Institut Beispiel", "partner")):
            self.notiz("Organisationen/%s.md" % name, "---\ntyp: organisation\nart: %s\n---\n# %s\n" % (art, name))
        for name, org in (("Erika Musterfrau", "Stadt Musterstadt"), ("Alex Beispiel", "Institut Beispiel")):
            self.notiz("Personen/%s.md" % name, "---\ntyp: person\norganisation: \"[[%s]]\"\n---\n# %s\n" % (org, name))
        self.notiz("Projekte/Stadt Musterstadt/Leitbild/Leitbild.md", "---\ntyp: projekt\nkunde: \"[[Stadt Musterstadt]]\"\nbeteiligte: [\"[[Alex Beispiel]]\"]\n---\n# Leitbild\n")

    def day(self, date, body, listed=""):
        self.notiz("Tage/2026/%s/%s.md" % (date[:7], date), "---\ntyp: daily\ndatum: %s\nkontakte: [%s]\n---\n# Tag\n\n%s\n" % (date, listed, body))

    def view(self):
        ix = daten.Index(self.v, self.TODAY)
        return ix.org_view("Organisationen/Stadt Musterstadt.md")

    def test_people_listed_in_the_head_count(self):
        self.day("2026-12-16", "## Abstimmung\n\nGespräch mit Erika Musterfrau.", "Erika Musterfrau, Alex Beispiel")
        v = self.view()
        self.assertEqual(v["letzter"], "2026-12-16")
        self.assertEqual([p["name"] for p in v["personen"]], ["Erika Musterfrau"])
        self.assertEqual([p["name"] for p in v["extern"]], ["Alex Beispiel"])

    def test_a_mere_mention_does_not_count(self):
        self.day("2026-12-16", "## Gedanke\n\nErika Musterfrau müsste man fragen.")
        self.assertEqual(self.view()["letzter"], "")

    def test_entry_with_only_other_organisations_does_not_count(self):
        self.day("2026-12-10", "## [[Leitbild]]\n\nErgebnis besprochen.")
        self.day("2026-12-20", "## [[Leitbild]]\n\nFolien mit [[Alex Beispiel]] gebaut.")
        self.day("2026-12-21", "## [[Leitbild]]\n\nFolien mit Alex Beispiel gebaut.", "Alex Beispiel")
        self.assertEqual(self.view()["letzter"], "2026-12-10")
        self.day("2026-12-22", "## [[Leitbild]]\n\nMit [[Alex Beispiel]] und [[Erika Musterfrau]] gesprochen.")
        self.assertEqual(self.view()["letzter"], "2026-12-22")

    def test_talk_in_the_project_folder_counts_a_paper_does_not(self):
        (self.v / "Projekte/Stadt Musterstadt/Leitbild/Leitbild.md").rename(self.v / "Projekte/Stadt Musterstadt/Leitbild/! Leitbild.md")
        self.notiz("Projekte/Stadt Musterstadt/Leitbild/Gespräche/2026-11-05 Auftakt.md", "---\ntyp: gespraech\n---\n# Auftakt\n")
        self.notiz("Projekte/Stadt Musterstadt/Leitbild/Artefakte/Konzept.md", "---\ntyp: notiz\ndatum: 2026-12-01\nprojekt: \"[[Leitbild]]\"\n---\n# Konzept\n")
        self.assertEqual(self.view()["letzter"], "2026-11-05")

    def test_daily_notes_about_the_client_without_a_linked_heading(self):
        (self.v / "Projekte/Stadt Musterstadt/Leitbild/Leitbild.md").rename(self.v / "Projekte/Stadt Musterstadt/Leitbild/! Leitbild.md")
        L = [("01", "Verweis", "→ [[Projekte/Stadt Musterstadt/Leitbild/! Leitbild|Leitbild]]"), ("02", "Datei", "→ [[Projekte/Stadt Musterstadt/Leitbild/Dokumente/Konzept.docx|Konzept]]"),
             ("03", "Person", "Erika Musterfrau hat angerufen."), ("04", "Name", "Die Stadt Musterstadt plant neu."), ("05", "Fremd", "Alex Beispiel kocht. Musterstadter Brot. Ein Leitbildner.")]
        for d, h, body in L:
            self.day("2026-12-" + d, "## %s\n\n%s" % (h, body))
        v = self.view()
        self.assertEqual([s["h"] for s in v["abschnitte"]], ["Name", "Person", "Datei", "Verweis"])
        self.assertEqual(v["letzter"], "")          # nachlesen ja, Kontakt nein

    def client(self, last):
        return {"name": "Stadt Musterstadt", "last": last, "proj": [{"name": "Leitbild", "group": "active", "status": "Umsetzung", "todos": 1, "last_talk": {"date": "2026-12-30"}}],
                "people": [{"name": "Erika Musterfrau", "src": "kunde", "status": "aktiv", "last": "2026-12-30"},
                           {"name": "Alex Beispiel", "src": "projekt", "other": True, "status": "aktiv", "last": "2026-12-30"}]}

    def test_phone_and_hint_show_the_same_value(self):
        now = dt.datetime(2026, 12, 31, 9, 0)
        x = unterwegs._kunden({"kunden": [self.client("2026-06-30")]}, now, {})[0]
        self.assertEqual((x["personen"], x["tage"]), (["Erika Musterfrau"], 184))
        self.assertIsNone(unterwegs._kunden({"kunden": [self.client("")]}, now, {})[0]["tage"])
        keys = lambda last: [h["k"] for h in hinweis.kandidaten({"kunden": [self.client(last)]}, now.date())]
        self.assertIn("still:Stadt Musterstadt", keys("2026-06-30"))
        self.assertNotIn("still:Stadt Musterstadt", keys("2026-12-20"))


class ClientTags(Basis):
    """A daily note about several clients: each client page shows only the tags of its own sections and projects."""
    def setUp(self):
        super().setUp()
        self.old = c.WORKPLACE, dict(c.LAST)

    def tearDown(self):
        c.WORKPLACE = self.old[0]
        c.LAST.clear()
        c.LAST.update(self.old[1])
        super().tearDown()

    def tags(self, database):
        day = dt.date.today().isoformat()
        for org, folder, project in (("Stadt Musterstadt", A, "Strategie"), ("Landkreis Beispiel", B, "Leitbild")):
            self.notiz("Organisationen/%s.md" % org, "---\ntyp: organisation\nart: kunde\n---\n# %s\n" % org)
            self.notiz("%s/%s.md" % (folder, project), "---\ntyp: projekt\nkunde: \"[[Organisationen/%s|%s]]\"\n---\n# %s\n" % (org, org, project))
        rel = "Tage/%s/%s/%s.md" % (day[:4], day[:7], day)
        self.notiz(rel, "---\ntyp: daily\ndatum: %s\ntags: [daily, akquise]\n---\n# Tag\n\n## [[%s/Strategie|Strategie]]\n\nTermin zu #smart-city\n\n"
                        "## [[%s/Leitbild|Leitbild]]\n\nRunde zu #vergaberecht\n" % (day, A, B))
        c.WORKPLACE = database
        c.LAST.update(ix=daten.Index(self.v), days=c.load_daily(self.v, dt.date.today(), dict(c.DEFAULT_CONFIG)), hide_tags=set())
        row = lambda name, folder, tag: {"name": name, "dir": folder, "path": "%s/%s.md" % (folder, name), "status": "aktiv", "group": "active", "done": 0, "talks": 0,
                                         "last_talk": None, "mtime": day, "tags": [tag], "slides": []}
        d = {"today": day, "projects": [row("Strategie", A, "web-app"), row("Leitbild", B, "beteiligung")], "contacts": [], "todos": []}
        ks = [{"name": "Stadt Musterstadt", "projects": ["Strategie"]}, {"name": "Landkreis Beispiel", "projects": ["Leitbild"]}]
        neu.kunden_details(ks, d, {"vault_path": str(self.v)})
        self.hints = [k.get("tag_hints") for k in ks]
        return [k["tags"] for k in ks]

    def test_only_own_sections_with_database(self):
        self.assertEqual(self.tags(True), [[], []])           # found tags are suggestions only
        self.assertEqual(self.hints, [["smart-city"], ["vergaberecht"]])

    def test_only_own_sections_without_database(self):
        self.assertEqual(self.tags(False), [["web-app", "smart-city"], ["beteiligung", "vergaberecht"]])


class Kleines(Basis):
    def test_verweis_nur_ganze_woerter(self):
        f = workplace.with_links
        self.assertEqual(f("Mit [[Rat]] sprechen", "Ratssitzung vorbereiten"), "Ratssitzung vorbereiten")
        self.assertEqual(f("Dokument [[Leitbild Alpha]] und [[Alpha]] lesen", "Dokument Leitbild Alpha lesen"), "Dokument [[Leitbild Alpha]] lesen")

    def test_listen_im_kopf_bleiben(self):
        self.assertEqual(c.frontmatter("---\na: [true, 2024.10]\n---\n")[0]["a"], ["true", "2024.10"])

    def test_nullzeichen(self):
        self.assertEqual(workplace.with_links("Mit [[Rat]]", "Mit \x007\x00 Rat"), "Mit 7 [[Rat]]")

    def test_eintrag_mit_leerzeile(self):
        self.notiz("Inbox/Brain Dump.md", "- Absatz eins\n\n  Absatz zwei\n- Zweiter Eintrag\n")
        self.assertEqual(c.load_inbox(self.v)["braindump"], ["- Absatz eins\nAbsatz zwei", "- Zweiter Eintrag"])

    def test_anfuehrungszeichen_im_kopf(self):
        t = '---\nfunktion: "Leitung \\"Digital\\""\nalias: ["a, b", "c \\"d\\""]\nart: \'kunde\'\n---\n'
        for fm in (c.frontmatter(t)[0], daten.frontmatter(t)[0]):
            self.assertEqual(fm["funktion"], 'Leitung "Digital"')
            self.assertEqual(fm["alias"], ["a, b", 'c "d"'])
            self.assertEqual(fm["art"], "kunde")

    def test_brain_dump_mehrzeilig(self):
        self.notiz("Inbox/Brain Dump.md", "# Brain Dump\n\n- 20.12. Idee\n  zweite Zeile\n  dritte Zeile\n- Nächste\n" + "".join("- Punkt %d\n" % i for i in range(60)))
        L = c.load_inbox(self.v)["braindump"]
        self.assertEqual((len(L), L[0]), (62, "- 20.12. Idee\nzweite Zeile\ndritte Zeile"))

    def test_fassung(self):
        self.assertEqual(server.version_key("\ufeffv2.0.86\r\n"), server.version_key("2.0.86"))

    def test_umbenannter_ordner_faellt_auf(self):
        self.notiz(A + "/! Strategie.md", "- [ ] Erste Sache\n")
        s = server.vault_sig(self.v)
        (self.v / A).rename(self.v / (A + " neu"))
        self.assertNotEqual(s, server.vault_sig(self.v))


class Inbox(Basis):
    """Ergebnis vom Aufräumen auf der Inbox-Seite."""

    def test_meldung_und_ordner_verglichen(self):
        self.notiz("Projekte/Stadt Musterstadt/Strategie/Dokumente/Bericht.pdf", "x")
        text = ("Fertig.\nABGELEGT | Bericht.pdf | Projekte/Stadt Musterstadt/Strategie/Dokumente/Bericht.pdf\n- ABGELEGT | Bild.png | Projekte/Gibt es nicht\n"
                "ABGELEGT | Liegt noch.txt | Projekte\nOFFEN | Vorlage.pptx | Zuordnung unklar.")
        r = neu.aufr_ergebnis(self.v, "eingang", text, ["Bericht.pdf", "Bild.png", "Liegt noch.txt", "Vorlage.pptx", "Still weg.txt"], ["Liegt noch.txt", "Vorlage.pptx"])
        self.assertEqual(r["text"], "Fertig.")
        self.assertEqual([(x["name"], x["da"]) for x in r["abgelegt"]], [("Bericht.pdf", True), ("Bild.png", False), ("Still weg.txt", False)])
        self.assertEqual([x["name"] for x in r["offen"]], ["Vorlage.pptx", "Liegt noch.txt"])

    def test_ziel_ausserhalb_bekommt_keinen_link(self):
        r = neu.aufr_ergebnis(self.v, "sprachnotizen", "ABGELEGT | Notiz | ../../etc", [], [])
        self.assertFalse(r["abgelegt"][0]["da"])

    def test_antwort_ohne_vereinbarte_zeilen(self):
        r = neu.aufr_ergebnis(self.v, "eingang", "Alles einsortiert.", [], [])
        self.assertEqual((r["text"], r["abgelegt"], r["offen"]), ("Alles einsortiert.", [], []))

    def test_protokoll_auch_ohne_umbruch(self):
        rel = c.PATHS["cockpit"] + "/Briefings/Protokoll Routinen.md"
        self.notiz(rel, "- 2026-12-21 20:06 · Inbox Upload: „a.pdf“ abgelegt in X/a.pdf- 2026-12-22 09:16 · Morgenbriefing: fertig\n- 2026-12-22 15:00 · Eingang: 0 Einträge\n")
        z, _ = neu.aufr_protokoll(self.v)
        self.assertEqual([(x["at"], x["art"], x["text"]) for x in z], [("2026-12-22T15:00", "Eingang", "0 Einträge"),
                                                                         ("2026-12-21T20:06", "Inbox Upload", "„a.pdf“ abgelegt in X/a.pdf")])

    def test_lauf_steht_nicht_doppelt(self):
        self.notiz(c.PATHS["cockpit"] + "/Briefings/Protokoll Routinen.md", "- 2026-12-22 15:00 · Eingang: 0 Einträge\n- 2026-12-20 10:00 · Eingang: 2 Dateien\n")
        r = neu.aufr_stand(self.v, {"inbox_log": [{"art": "eingang", "von": "2026-12-22T14:58", "at": "2026-12-22T15:01"}]})
        self.assertEqual([x["at"] for x in r["frueher"]], ["2026-12-20T10:00"])


class InboxDateien(Basis):
    """Dateien im Inbox Upload: Die KI entscheidet, work/place verschiebt und prüft nach."""

    def setUp(self):
        super().setUp()
        self.up = self.v / c.PATHS["inbox"] / "Inbox Upload"
        self.up.mkdir(parents=True)
        for d in (A, B):
            self.notiz(d + "/%s.md" % d.rsplit("/", 1)[-1], "# Projekt\n")
        self.P = [{"name": d.rsplit("/", 1)[-1], "dir": d, "is_dir": True, "kunde": d.split("/")[1], "group": "active"} for d in (A, B)]

    def test_ziel_ist_immer_dokumente_im_projekt(self):
        z = es.ziel(self.v, self.P, "Strategie")
        self.assertEqual((z["ordner"], z["projekt"]), (A + "/Dokumente", "Strategie"))
        self.assertEqual(es.ziel(self.v, self.P, "Strategie (Stadt Musterstadt)")["ordner"], A + "/Dokumente")
        self.assertEqual(es.ziel(self.v, self.P, "", A)["ordner"], A + "/Dokumente")

    def test_nur_kunde_oder_ausserhalb_ist_kein_ziel(self):
        self.assertIsNone(es.ziel(self.v, self.P, "", "Projekte/Stadt Musterstadt"))
        self.assertIsNone(es.ziel(self.v, self.P, "", "../.."))
        self.assertIsNone(es.ziel(self.v, self.P, "", c.PATHS["inbox"] + "/Inbox Upload", True))
        self.assertIsNone(es.ziel(self.v, self.P, "Gibt es nicht"))
        self.assertEqual(es.ziel(self.v, self.P, "", "Projekte/Stadt Musterstadt", True)["projekt"], "")      # selbst gewählt: erlaubt

    def test_antwort_mit_fehlern(self):
        gut = es.antwort('Text\nEINSORTIERT:\n[{"name": "a.pdf", "projekt": "Strategie", "sicher": true, "notizen": "Eins"}]')
        self.assertEqual((gut["a.pdf"]["sicher"], gut["a.pdf"]["notizen"]), (True, ["Eins"]))
        halb = es.antwort('EINSORTIERT:\n[{"name": "a.pdf", "sicher": "ja"}, {"name": "b.pdf", "projekt": "Str')
        self.assertEqual((list(halb), halb["a.pdf"]["sicher"]), (["a.pdf"], False))
        self.assertEqual(es.antwort("Ich konnte nichts lesen."), {})

    def test_ohne_antwort_gibt_es_trotzdem_einen_eintrag(self):
        (self.up / "a.txt").write_text("x", encoding="utf-8")
        v = es.vorschlag(self.v, self.P, self.up, "a.txt", None)
        self.assertEqual((v["sicher"], v["ziel"], v["gelesen"]), (False, "", False))
        self.assertTrue(v["grund"])

    def test_sicher_ohne_gueltiges_ziel_wird_zur_frage(self):
        (self.up / "a.txt").write_text("x", encoding="utf-8")
        r = es.antwort('EINSORTIERT: [{"name": "a.txt", "projekt": "Gibt es nicht", "sicher": true, "alternativen": ["Leitbild"]}]')["a.txt"]
        v = es.vorschlag(self.v, self.P, self.up, "a.txt", dict(r, sicher=False))
        self.assertEqual((v["sicher"], v["projekt"]), (False, "Leitbild"))
        self.assertFalse(es.vorschlag(self.v, self.P, self.up, "a.txt", dict(r, alternativen=[]))["sicher"])
        self.assertFalse(es.vorschlag(self.v, self.P, self.up, "a.txt", r)["sicher"])      # die Alternative war nur zweite Wahl

    def test_verschieben_ueberschreibt_nie(self):
        ziel = self.v / A / "Dokumente"
        for t in ("eins", "zwei"):
            (self.up / "a.txt").write_text(t, encoding="utf-8")
            es.verschieben(self.up / "a.txt", ziel)
        self.assertEqual([(ziel / n).read_text(encoding="utf-8") for n in ("a.txt", "a (2).txt")], ["eins", "zwei"])
        self.assertEqual(list(self.up.iterdir()), [])

    def test_geaenderte_datei_verliert_den_vorschlag(self):
        f = self.up / "a.txt"
        f.write_text("x", encoding="utf-8")
        st = {"inbox_vorschlag": {"a.txt": {"ziel": A, "gelesen": True, "stand": es.stand(f)}, "weg.txt": {"ziel": A, "stand": "d1-1"}}}
        self.assertEqual(list(neu.inbox_vorschlaege(self.v, st)), ["a.txt"])
        f.write_text("anderer Inhalt", encoding="utf-8")
        self.assertEqual(neu.inbox_vorschlaege(self.v, st), {})

    def test_systemdateien_und_leere_ordner_zaehlen_nicht(self):
        (self.up / "desktop.ini").write_text("x", encoding="utf-8")
        (self.up / "Leer").mkdir()
        (self.up / "_to_delete").mkdir()
        (self.up / "a.txt").write_text("x", encoding="utf-8")
        ib = c.load_inbox(self.v)
        self.assertEqual((ib["upload"], ib["upload_files"], [f["rel"] for f in ib["upload_all"]]), (["a.txt"], 1, ["a.txt"]))


class Handy(unittest.TestCase):
    def test_client_year_comes_from_the_analysis(self):
        data = {"radar": {"items": [{"typ": "person", "name": "Stadt Musterstadt", "m": [9]}, {"typ": "kunde", "name": "Stadt Musterstadt (Kreis)", "m": [0, 2, 5]}]}}
        year = lambda name: analyse.client_year(data, name)
        self.assertEqual((year("Stadt Musterstadt"), year("Gemeinde Probe"), analyse.client_year(None, "x")), ([0, 2, 5], [], []))
        K = {"kunden": [{"name": "Stadt Musterstadt"}, {"name": "Gemeinde Probe"}]}
        now = dt.datetime(2026, 12, 31, 9)
        self.assertEqual([k["year"] for k in unterwegs._kunden(K, now, {}, year)], [[0, 2, 5], []])
        self.assertEqual([k["year"] for k in unterwegs._kunden(K, now, {})], [[], []])      # Auswertung noch nicht gerechnet

    def test_phone_files_are_complete_and_the_same(self):
        """Alles, was die Handy-App lädt, steht im Webspace-Paket und im Vorrat ohne Netz. Bilder und Schrift sind dieselben wie am PC."""
        phone, web = (Path(unterwegs.__file__).parent / x for x in ("unterwegs", "web"))
        css, js = (phone / "app.css").read_text(encoding="utf-8"), (phone / "app.js").read_text(encoding="utf-8")
        used = set(re.findall(r"url\(([^#)]+)\)", css))
        self.assertEqual(len(used), 4)
        self.assertLessEqual(used, set(unterwegs.WEB_DATEIEN))
        for name in used:
            self.assertIn('"%s"' % name, (phone / "sw.js").read_text(encoding="utf-8"))
            self.assertEqual((phone / name).read_bytes(), (web / ("glass" if name.endswith(".jpg") else "vendor/fonts") / name).read_bytes(), name)
        self.assertNotRegex(js, r"\sstyle=")      # die Regeln des Webspace verbieten eigene Stile im Text
        self.assertGreaterEqual(min(float(x) for x in re.findall(r"font(?:-size)?:[^;}]*?([\d.]+)px", css)), 12)

    def test_notiz_zum_projekt(self):
        key = b"k" * 32
        try:
            blob = unterwegs.verschluesseln(key, "eingang", "g", '{"typ":"text","text":"Hallo","zweck":"notiz","projekt":"Lange  Projektbezeichnung"}'.encode())
        except RuntimeError as ex:
            self.skipTest(str(ex))
        d = unterwegs.eingang_lesen(key, "g", blob)
        self.assertEqual((d["zweck"], d["projekt"], d["person"]), ("notiz", "Lange Projektbezeichnung", ""))

    def test_wiederholung_und_fehler_beim_uebernehmen(self):
        """Jede Nachricht vom Handy kommt genau einmal an; scheitert das Eintragen, bleibt sie im Datenordner."""
        key, taken, logs, box = b"k" * 32, [], [], {}
        try:
            pack = lambda d: unterwegs.verschluesseln(key, "eingang", "g", json.dumps(d).encode())
            box.update({"1": pack({"typ": "text", "text": "Neu", "msg_id": "m1"}), "2": pack({"typ": "text", "text": "Neu", "msg_id": "m1"}),
                        "3": pack({"typ": "text", "text": "Alt" * 9000}), "4": pack({"typ": "text", "text": "Fehler", "msg_id": "m4"})})
        except RuntimeError as ex:
            self.skipTest(str(ex))
        fail_ack = {"3"}

        def call(url, a, body=None, token="", timeout=0):
            if a == "pc_eingang":
                return {"pakete": [{"geraet": "g", "id": k} for k in sorted(box)]}
            if a == "pc_holen":
                return {"paket": box[body["id"]]}
            if body["id"] in fail_ack:
                fail_ack.clear()
                raise unterwegs.Fehler("Keine Verbindung")
            box.pop(body["id"])

        def take(cfg, gid, pid, d):
            if d["text"] == "Fehler":
                raise RuntimeError("Platte voll")
            taken.append(d["text"])
        with tempfile.TemporaryDirectory() as tmp:
            store = unterwegs.Ablage(Path(tmp))
            store.schreib({"geraete": {"g": {"schluessel": unterwegs.b64u(key)}}})
            with mock.patch.multiple(server, UW_ABLAGE=store, DATA_DIR=Path(tmp), uw_verarbeiten=take, mobil_log=logs.append, ui_refresh_soon=lambda: None), \
                    mock.patch.object(unterwegs, "aufruf", call), mock.patch.object(server.traceback, "print_exc"):
                with self.assertRaises(unterwegs.Fehler):
                    server.uw_eingang({}, "", "")
                server.uw_eingang({}, "", "")
            self.assertEqual((taken, box), (["Neu", "Alt" * 9000], {}))
            self.assertEqual((Path(tmp) / "unterwegs/ton/beiseite/4.txt").read_text(encoding="utf-8"), "Fehler")
            self.assertIn("unterwegs/ton/beiseite", logs[0])

    def test_vorschlaege_nennen_ihre_art(self):
        """Das Handy zeigt, was ein Tipp auslöst. Dafür braucht es Art und Link, aber nie einen, der keine Internetadresse ist."""
        news = [{"title": "Förderaufruf", "link": "https://example.org/1", "summary": "Worum es geht", "date": "2026-12-20"}]
        V = [{"id": "1", "art": "quelle", "titel": "example.org", "status": "offen", "key": "k", "daten": {"typ": "news", "url": "https://example.org/feed"}},
             {"id": "2", "art": "chance", "titel": "Förderaufruf", "status": "offen", "key": "https://example.org/1", "daten": {"text": "Prüfen"}},
             {"id": "3", "art": "quelle", "titel": "x", "status": "offen", "key": "k3", "daten": {"typ": "news", "url": "javascript:alert(1)"}},
             {"id": "4", "art": "regel", "titel": "x", "status": "abgelehnt", "daten": {}}]
        L = unterwegs._suggestions(V, news)
        self.assertEqual([(x["art"], x["typ"], x["link"], x["worum"]) for x in L],
                         [("quelle", "news", "https://example.org/feed", ""), ("chance", "", "https://example.org/1", "Worum es geht"), ("quelle", "news", "", "")])

    def test_horizont_ist_ein_ausschnitt(self):
        now = dt.datetime(2026, 12, 28, 9)
        data = {"newsNames": {"MU": "Stadt Musterstadt"}, "newsAll": [{"title": t, "date": d, "link": "https://example.org/" + t, "kunden": ["MU"]} for t, d in (("alt", "2026-12-13"), ("rand", "2026-12-14"), ("neu", "2026-12-28T07:00"))],
                "evAll": [{"title": t, "von": v, "bis": b, "status": s} for t, v, b, s in (("vorbei", "2026-12-01", "2026-12-02", ""), ("läuft", "2026-12-27", "2026-12-29", ""), ("bald", "2027-01-10", "2027-01-10", "dabei"),
                                                                                          ("weg", "2027-01-11", "2027-01-11", "nein"), ("fern", "2027-06-01", "2027-06-01", ""))]}
        h = unterwegs._horizon(data, now)
        self.assertEqual(([n["titel"] for n in h["news"]], [e["titel"] for e in h["events"]], h["news"][0]["kunden"]), (["neu", "rand"], ["läuft", "bald"], ["Stadt Musterstadt"]))
        data["newsAll"] = [{"title": "n%d" % i, "date": "2026-12-28"} for i in range(130)]
        h = unterwegs._horizon(data, now)
        self.assertEqual((len(h["news"]), h["news_mehr"]), (100, 30))

    def test_news_und_events_vom_handy(self):
        """Vom Handy kommt nur die Kennung. Was eingetragen wird, liest der PC aus seinem eigenen Bestand."""
        n = {"title": "Meldung", "link": "https://example.org/1", "source": "Zeitung", "date": "2026-12-28"}
        e = {"title": "Tagung", "von": "2027-01-10", "ort": "Musterstadt", "id": None}
        tasks_, kept, marks = [], [], []
        with mock.patch.multiple(server, ui_get=lambda: {"newsAll": [n], "evAll": [e]}, radar_task=lambda cfg, r: tasks_.append(r["text"]), event_act=lambda cfg, r: marks.append((r["status"], r["event"]["title"])), mobil_log=lambda t: None), \
                mock.patch.object(c, "news_keep", lambda vault, r: kept.append(r["title"])):
            go = lambda **d: server.uw_horizon({"vault_path": "x"}, d)
            go(typ="news", op="task", ref=unterwegs.news_ref(n), titel="gefälscht")
            go(typ="news", op="keep", ref=unterwegs.news_ref(n))
            go(typ="event", op="task", ref=unterwegs.event_ref(e))
            go(typ="event", op="status", ref=unterwegs.event_ref(e), status="dabei")
            with self.assertRaises(c.Conflict):
                go(typ="news", op="task", ref="gibt es nicht")
        self.assertEqual(tasks_, ["Meldung prüfen: Meldung https://example.org/1", "Veranstaltung prüfen: Tagung am 10.01.2027 (Musterstadt)"])
        self.assertEqual((kept, marks), (["Meldung"], [("dabei", "Tagung")]))

    VIEW = {"name": "Portal", "kunde": "Stadt Musterstadt", "status": "Beauftragt", "group": "active", "mtime": "2026-12-20", "facts": {"kontakt": "2026-12-22"},
            "signals": [{"k": "prep", "t": "Termin morgen ohne Vorbereitung", "s": "Auftakt", "arg": "e1"}, {"k": "plansug", "t": "2 Vorschläge", "s": ""}, {"k": "up", "t": "Viel Bewegung", "s": ""}],
            "events": [{"key": "e1", "title": "Auftakt", "start": "2026-12-30T10:00", "end": "2026-12-30T11:00", "prep": False, "note": "Geheimer Hinweis"}],
            "todos": [{"text": "Alt", "due": "2026-12-01", "sched": None, "path": "p.md", "line": 1, "raw": "- [ ] Alt"}, {"text": "Verschoben", "due": "2026-12-01", "sched": "2027-01-04", "path": "p.md", "line": 2, "raw": "- [ ] Verschoben"},
                      {"text": "Ohne Tag", "due": None, "sched": None, "path": "p.md", "line": 3, "raw": "- [ ] Ohne Tag"}],
            "people": [{"name": "Erika Musterfrau", "inst": "Stadt Musterstadt", "src": "beteiligt"}, {"name": "Nur Vorschlag", "src": "vorschlag"}],
            "timeline": [{"d": "2026-12-22", "t": "Portal", "k": "daily", "rel": "Tage/x.md"}, {"d": "2026-12-20", "t": "Abstimmung", "k": "gespraech", "rel": "g.md"}, {"d": "2026-12-01", "t": "Alt", "k": "frist"},
                         {"d": "2027-01-10", "t": "Phase 1", "k": "meilenstein", "done": False}, {"d": "2026-12-10", "t": "Start", "k": "meilenstein", "done": True}],
            "secs": [{"text": "Vertraulicher Inhalt"}]}

    def test_projektkarte(self):
        """Gründe kommen vom PC, der Verlauf nennt nur Titel und Datum, keine Inhalte und keine Vorschläge."""
        now = dt.datetime(2026, 12, 29, 12)
        meet = [{"datum": "2026-12-20", "name": "Abstimmung"}, {"datum": "2026-12-18T09:00", "name": "Vorgespräch"}, {"datum": "2026-12-29", "name": "Heute ohne Uhrzeit"}, {"datum": "2026-12-29 09:00", "name": "Heute früh"}, {"datum": "2026-12-30T10:00", "name": "Auftakt"}]
        p = unterwegs.project_card(self.VIEW, meet, True, now)
        self.assertEqual(([g["k"] for g in p["gruende"]], p["favorit"], p["zuletzt"], p["aufgaben"]), (["prep"], True, "2026-12-22", 3))
        self.assertEqual([(x["d"], x["k"], x["t"]) for x in p["bisher"]], [("2026-12-29", "termin", "Heute früh"), ("2026-12-22", "notiz", "Eintrag in der Daily Note"), ("2026-12-20", "gespraech", "Abstimmung"),
                                                                           ("2026-12-18", "termin", "Vorgespräch"), ("2026-12-10", "meilenstein", "Start")])
        self.assertEqual([(x["d"], x["t"], x.get("warn")) for x in p["geplant"]], [("2026-12-01", "Alt", 1), ("2026-12-30T10:00", "Auftakt", 1), ("2027-01-04", "Verschoben", None), ("2027-01-10", "Phase 1", None)])
        self.assertEqual([x["name"] for x in p["personen"]], ["Erika Musterfrau"])
        for secret in ("Vertraulich", "Geheimer", "Nur Vorschlag", "Tage/x.md"):
            self.assertNotIn(secret, json.dumps(p, ensure_ascii=False))

    def test_viele_alte_fristen_verdraengen_nichts(self):
        v = dict(self.VIEW, signals=[], timeline=[{"d": "2026-12-%02d" % (i % 28 + 1), "t": "n%d" % i, "k": "gespraech"} for i in range(60)],
                 todos=[{"text": "a%d" % i, "due": "2026-11-01", "sched": None, "path": "p", "line": i, "raw": "x"} for i in range(40)])
        p = unterwegs.project_card(v, [], False, dt.datetime(2026, 12, 29, 12))
        self.assertEqual((len(p["geplant"]), p["geplant_n"], p["geplant"][-1]["t"]), (11, 41, "Auftakt"))
        self.assertEqual((len(p["bisher"]), p["bisher_n"], len(p["offen"]), p["aufgaben"]), (30, 60, 15, 40))

    def test_private_projekte_nur_mit_schalter(self):
        P = [{"name": "Portal", "label": "", "group": "active", "dir": "Projekte/Portal", "kunde": "Stadt Musterstadt"}, {"name": "Umzug", "label": "privat", "group": "active", "dir": "Projekte/Umzug"},
             {"name": "Garten", "label": "", "group": "paused", "dir": "Projekte/Privat/Garten", "kunde": "Privat"}, {"name": "Fertig", "label": "", "group": "done", "dir": "Projekte/Fertig"}, {"name": "Buch", "label": "", "group": "occasional", "dir": "Projekte/Eigene Projekte/Buch", "kunde": "Eigene Projekte"}]
        people = {"workplace": True, "people": [{"name": "Erika Musterfrau", "projekte": ["Portal", "Umzug"]}]}
        cfg = lambda on: {"vault_path": "x", "app": {"no_client_folders": ["Eigene Projekte", "Intern", "Privat"], "phone_private_projects": on}}
        with mock.patch.multiple(server.workplace, projects=lambda: P, view=lambda vault, cfg, name, *a: dict(self.VIEW, name=name)), mock.patch.dict(c.LAST, {"ix": None}), mock.patch.dict(server._uw), mock.patch.object(server, "kontakte", lambda cfg: people):
            now = dt.datetime(2026, 12, 29, 12)
            off, on = server.uw_projects(cfg(False), {}, ["Buch"], now), server.uw_projects(cfg(True), {}, [], now)
            self.assertEqual([(x["name"], x["eigen"], x["favorit"]) for x in off], [("Portal", "", False), ("Buch", "Eigenes Projekt", True)])
            self.assertEqual([(x["name"], x["eigen"]) for x in on], [("Portal", ""), ("Umzug", "Privat"), ("Garten", "Privat"), ("Buch", "Eigenes Projekt")])
            self.assertEqual([server.uw_personen(cfg(x), {})[0]["projekte"] for x in (False, True)], [["Portal"], ["Portal", "Umzug"]])
        self.assertIs(server.APP_DEFAULTS["phone_private_projects"], False)

    def test_favorit_vom_handy(self):
        key, calls = b"k" * 32, []
        try:
            read = lambda **d: unterwegs.eingang_lesen(key, "g", unterwegs.verschluesseln(key, "eingang", "g", json.dumps(d).encode()))
            d = read(typ="favorit", projekt="Portal", an=False)
        except RuntimeError as ex:
            self.skipTest(str(ex))
        with self.assertRaises(ValueError):
            read(typ="favorit", projekt=" ")
        with mock.patch.multiple(server, wp_act=lambda cfg, r: calls.append(r), mobil_log=lambda t: None), mock.patch.object(server.workplace, "projects", lambda: [{"name": "Portal"}]):
            server.uw_verarbeiten({"vault_path": "x"}, "g", "1", d)
            with self.assertRaises(c.Conflict):
                server.uw_verarbeiten({"vault_path": "x"}, "g", "2", read(typ="favorit", projekt="Gibt es nicht", an=True))
        self.assertEqual(calls, [{"op": "pin_project", "project": "Portal", "off": True}])

    def test_notiz_zum_termin_steht_beim_projekt(self):
        """Die Rückfrage nach dem Termin: Die Notiz verweist auf Projekt und Termin. Passt ein gekürzter Name zu zwei Projekten, gilt keins."""
        long, taken = "Digitalisierung der Bauverwaltung und der Liegenschaften, Teil ", []
        P = [{"name": n, "path": "Projekte/%s.md" % n} for n in ("Portal", long + "eins", long + "zwei")]
        note = lambda name: server.uw_text({"zweck": "notiz", "termin": {"titel": "Auftakt", "start": "2026-12-29T10:00", "projekt": name}}, "Besprochen")
        with mock.patch.multiple(server, handy_take=lambda text, head, path: taken.append((text, head, path)) or "Tage/x.md", mobil_log=lambda t: None), mock.patch.object(server.workplace, "projects", lambda: P):
            note("Portal")
            note(unterwegs._kurz(long + "eins", 60))
        self.assertIn("[[Projekte/Portal|Portal]]", taken[0][1])
        self.assertEqual(taken[0][2], "Projekte/Portal.md")
        self.assertIn("Termin „Auftakt“ am 29.12. 10:00 Uhr", taken[0][0])
        self.assertEqual(taken[1][1:], ("", ""))

    def test_horizont_nachricht_wird_geprueft(self):
        key = b"k" * 32
        send = lambda **d: unterwegs.eingang_lesen(key, "g", unterwegs.verschluesseln(key, "eingang", "g", json.dumps(d).encode()))
        self.assertEqual(send(typ="news", ref="a", op="keep")["op"], "keep")
        self.assertEqual(send(typ="event", ref="a", op="status", status="")["status"], "")
        for bad in (dict(typ="news", ref="a", op="status", status="dabei"), dict(typ="event", ref="a", op="keep"), dict(typ="news", ref="", op="task"), dict(typ="event", ref="a", op="status", status="x"), dict(typ="event", ref="a", op="status")):
            with self.assertRaises(ValueError):
                send(**bad)

    def test_vorschlag_als_aufgabe(self):
        """„Als Aufgabe speichern“ übernimmt den Vorschlag nicht, sondern merkt ihn zum Prüfen vor."""
        st = {"vorschlaege": [{"id": "1", "art": "quelle", "titel": "example.org", "beleg": "News-Quelle", "status": "offen", "daten": {"url": "https://example.org/feed"}}]}
        tasks_ = []
        with mock.patch.multiple(server, state_get=lambda: st, state_update=lambda f: f(st), radar_task=lambda cfg, r: tasks_.append(r["text"]), akt_log=lambda *a: None, ui_refresh_soon=lambda: None,
                                 vs_apply=lambda *a: self.fail("darf nicht übernommen werden")):
            self.assertEqual(server.vs_set({}, {"ids": ["1"], "mode": "task"})["n"], 1)
        self.assertEqual((tasks_, st["vorschlaege"][0]["status"]), (["Vorschlag prüfen: example.org (News-Quelle) https://example.org/feed"], "angenommen"))

    def test_personen(self):
        L = unterwegs._personen([{"name": "Erika Musterfrau", "org": "Stadt Musterstadt", "telefon": "0000 1", "email": "e@example.org", "letzter": "2026-12-01"},
                                 {"name": "Alex Beispiel", "orgs": [{"name": "Muster GmbH"}, {"name": "Verein Beispiel"}]},
                                 {"name": "Erika Musterfrau", "org": "Stadt Musterstadt"}], [{"person": "Erika Musterfrau", "text": "Plan senden", "mine": True}])
        self.assertEqual([p["name"] for p in L], ["Alex Beispiel", "Erika Musterfrau"])
        self.assertEqual(L[0]["orgs"], ["Muster GmbH", "Verein Beispiel"])
        self.assertEqual((L[1]["tel"], L[1]["zusagen"][0]["text"]), ("0000 1", "Plan senden"))

    def test_verweis_auf_die_kontaktkarte(self):
        class Ix:
            def people(self):
                return [{"name": "Alex Beispiel"}, {"name": "Erika Musterfrau"}, {"name": "Erika Musterfrau"}]

            def find(self, name, art):
                return {"rel": "Personen/%s.md" % name, "name": name} if name != "Unbekannt" else None
        alt = server.ix_now, server.load_cfg         # load_cfg stellt die Ordnernamen für alle Tests um
        server.ix_now, server.load_cfg = lambda cfg: Ix(), dict
        try:
            self.assertIn("Kontakt: [[Personen/Alex Beispiel|Alex Beispiel]]", server.uw_karte({"person": "Alex Beispiel"}))
            self.assertEqual(server.uw_karte({"person": "Erika Musterfrau"}), "")      # Name doppelt: nicht raten
            self.assertEqual(server.uw_karte({"kunde": "Unbekannt"}), "")
        finally:
            server.ix_now, server.load_cfg = alt


class Datenbank(Basis):
    """2.0.91: Aufgaben und Kalendertermine stehen mit fester Nummer in der Datenbank."""
    VON, BIS = "2026-12-01", "2027-03-31"

    def setUp(self):
        super().setUp()
        self.wp, c.WORKPLACE = c.WORKPLACE, True
        self.k = K.Kern(self.v, create=True)
        self.org = self.k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
        self.k.save("organisation", {"name": "Landkreis Beispiel", "art": "kunde"})
        self.per = self.k.save("person", {"name": "Erika Musterfrau", "organisation": "Stadt Musterstadt"})
        self.p1 = self.k.save("projekt", {"name": "Strategie", "kunde": "Stadt Musterstadt", "phase": "Beauftragt"})
        self.p2 = self.k.save("projekt", {"name": "Leitbild", "kunde": "Landkreis Beispiel", "phase": "Beauftragt"})
        for pid, pf in ((self.p1, A + "/! Strategie.md"), (self.p2, B + "/! Leitbild.md")):
            self.k.db.execute("UPDATE projekt SET document_id = ? WHERE id = ?", (self.k.document(pf), pid))
        self.notiz(B + "/! Leitbild.md", "# Leitbild\n\n## Aufgaben\n\n- [ ] Vorhandene Aufgabe 🆔 A-50\n")
        self.alt = server.load_cfg, server.STATE_PATH
        server.load_cfg = lambda: {"vault_path": str(self.v), "app": {}}
        server.STATE_PATH = self.v / "state-test.json"

    def tearDown(self):
        self.k.close()
        server.load_cfg, server.STATE_PATH = self.alt
        c.WORKPLACE = self.wp
        super().tearDown()

    def ev(self, start, title, kid="", **kw):
        e = {"start": start, "end": start[:11] + "23:00" if len(start) > 10 else start, "title": title, "loc": "", "allday": False, "recurring": False, "kid": kid}
        e.update(kw)
        return e

    def sync(self, *evs, frisch=True):
        return self.k.kalender_sync(list(evs), self.VON, self.BIS, frisch)

    def nr(self, m, key):
        return m[key]["nr"]

    # ---- Kalender
    def test_termin_behaelt_nummer_beim_verschieben(self):
        for kid in ("", "o:abc"):
            with self.subTest(kid=kid):
                a, b = "2026-12-28T10:00|Lenkungskreis " + kid, "2027-01-08T14:00|Lenkungskreis " + kid
                n1 = self.sync(self.ev(a[:16], a[17:], kid))[0][a]
                self.k.save("termin", {"projekt": "Strategie", "teilnehmende": "Erika Musterfrau", "notiz": "Plan mitnehmen"}, n1["id"])
                m, rep = self.sync(self.ev(b[:16], b[17:], kid))
                self.assertEqual(m[b]["nr"], n1["nr"])
                self.assertEqual((m[b]["projekt"], m[b]["personen"], m[b]["notiz"]), ("Strategie", ["Erika Musterfrau"], "Plan mitnehmen"))
                self.assertEqual(rep["verschoben"], [(a, b)])
                self.assertEqual(m[b]["frueher"], [a])

    def test_umbenannt_nur_mit_gemeinsamem_wort(self):
        n = self.nr(self.sync(self.ev("2026-12-28T10:00", "Workshop Leitbild"))[0], "2026-12-28T10:00|Workshop Leitbild")
        m = self.sync(self.ev("2026-12-28T10:00", "Leitbild, zweiter Teil"))[0]
        self.assertEqual(self.nr(m, "2026-12-28T10:00|Leitbild, zweiter Teil"), n)
        m, rep = self.sync(self.ev("2026-12-28T10:00", "Zahnarzt"))
        self.assertNotEqual(self.nr(m, "2026-12-28T10:00|Zahnarzt"), n)
        self.assertEqual((rep["neu"], rep["entfallen"]), (1, 1))

    def test_kennung_mit_neuem_titel_und_neuer_zeit(self):
        n = self.nr(self.sync(self.ev("2026-12-28T10:00", "Alt", "i:x"))[0], "2026-12-28T10:00|Alt")
        self.assertEqual(self.nr(self.sync(self.ev("2027-01-05T09:00", "Ganz anders", "i:x"))[0], "2027-01-05T09:00|Ganz anders"), n)

    def test_serie_ohne_kennung_rutscht_nicht(self):
        ev = lambda d: self.ev(d + "T09:00", "Wochenrunde", recurring=True)
        m1 = self.sync(ev("2026-12-07"), ev("2026-12-14"), ev("2026-12-21"))[0]
        m2, rep = self.sync(ev("2026-12-07"), ev("2026-12-21"), ev("2026-12-28"))
        self.assertEqual(self.nr(m2, "2026-12-21T09:00|Wochenrunde"), self.nr(m1, "2026-12-21T09:00|Wochenrunde"))
        self.assertNotIn(self.nr(m2, "2026-12-28T09:00|Wochenrunde"), [x["nr"] for x in m1.values()])
        self.assertEqual((rep["neu"], rep["entfallen"], rep["verschoben"]), (1, 1, []))

    def test_gleiche_kennung_fuer_ganze_serie_wird_ignoriert(self):
        m, rep = self.sync(self.ev("2026-12-07T09:00", "Runde", "o:s"), self.ev("2026-12-14T09:00", "Runde", "o:s"))
        self.assertEqual((len({x["nr"] for x in m.values()}), rep["mit_id"]), (2, 0))

    def test_entfallen_und_wieder_da(self):
        e, f = self.ev("2026-12-28T10:00", "Abstimmung"), self.ev("2026-12-29T10:00", "Anderes")
        n = self.sync(e, f)[0]["2026-12-28T10:00|Abstimmung"]
        self.k.save("termin", {"projekt": "Strategie"}, n["id"])
        self.sync(f)
        self.assertTrue(self.k.get("termin", n["id"])["entfallen"])
        self.assertIn("entfallen", [i["art"] for i in self.k.pruefen()])
        m = self.sync(e, f)[0]
        self.assertEqual((m["2026-12-28T10:00|Abstimmung"]["nr"], self.k.get("termin", n["id"])["entfallen"]), (n["nr"], None))

    def test_leerer_oder_alter_kalender_aendert_nichts(self):
        L = [self.ev("2026-12-%02dT10:00" % d, "Termin %d" % d) for d in range(10, 28)]
        self.sync(*L)
        self.assertEqual(self.sync()[1]["unsicher"], 18)
        self.assertEqual(self.sync(*L[:3])[1]["unsicher"], 15)
        self.sync(self.ev("2026-12-30T10:00", "Neu"), frisch=False)
        self.assertEqual([x for x in self.k.rows("termin") if x["entfallen"]], [])
        self.assertEqual(len(self.k.rows("termin")), 18)

    def test_privates_bleibt_draussen(self):
        m = self.sync(self.ev("2026-12-28T10:00", "Arzt", private=True), self.ev("2026-12-28T11:00", "Privater Termin"), self.ev("2026-12-28T12:00", "Sport", cats=["Privat"]),
                      self.ev("2026-12-28T13:00", "Sie folgen: Team", follow=True), self.ev("2026-12-28T14:00", "Privatisierung Stadtwerke"))[0]
        self.assertEqual(list(m), ["2026-12-28T14:00|Privatisierung Stadtwerke"])
        self.assertEqual(len(self.k.rows("termin")), 1)

    def test_mehrtaegig_ein_eintrag(self):
        m = self.sync(*[self.ev("2026-12-%dT00:00" % d, "Messe", allday=True) for d in (28, 29, 30)])[0]
        self.assertEqual((len(m), len({x["nr"] for x in m.values()})), (3, 1))
        r = self.k.rows("termin")[0]
        self.assertEqual((r["beginn"], r["ende"]), ("2026-12-28", "2026-12-30"))

    def test_zeit_gehoert_dem_kalender(self):
        n = self.sync(self.ev("2026-12-28T10:00", "Abstimmung"))[0]["2026-12-28T10:00|Abstimmung"]
        with self.assertRaises(K.KernFehler):
            self.k.save("termin", {"beginn": "2026-12-29T10:00"}, n["id"])
        with self.assertRaises(K.KernFehler):
            self.k.delete("termin", n["id"])
        self.k.save("termin", {"titel": "Abstimmung", "beginn": "2026-12-28T10:00", "projekt": "Strategie"}, n["id"])
        self.sync(self.ev("2026-12-28T15:00", "Abstimmung"))          # danach verschoben: Zurücknehmen geht trotzdem, die Zeit bleibt
        self.k.undo(next(p["nr"] for p in self.k.protokoll() if p["ref_id"] == n["id"]))
        r = self.k.get("termin", n["id"])
        self.assertEqual((r["projekt_id"], r["beginn"]), (None, "2026-12-28T15:00"))

    def test_kalendertermine_ohne_spiegel(self):
        self.sync(self.ev("2026-12-28T10:00", "Abstimmung"))
        self.k.save("termin", {"titel": "Eigener Termin", "beginn": "2026-12-29T10:00"})
        self.assertEqual([p for p in self.k._want() if "Abstimmung" in p], [])
        self.assertEqual(len([p for p in self.k._want() if "Eigener Termin" in p]), 1)

    def test_zweiter_lauf_schreibt_nichts(self):
        L = [self.ev("2026-12-28T10:00", "A-Termin", "o:1"), self.ev("2026-12-28T10:00", "B-Termin")]
        self.sync(*L)
        vor = self.k.db.total_changes
        self.sync(*L)
        self.assertEqual(self.k.db.total_changes, vor)

    # ---- Aufgaben: gelten in der Datenbank, die Zeile in der Notiz ist Ausgabe
    def lauf(self):
        """Neue Zeilen übernehmen. Gibt zurück, wo Notiz und Aufgabe auseinandergehen: {Text: Angaben der Notiz}."""
        TN = server.tasks_note
        TN.read(self.v, CFG, self.k, quiet=0, own=lambda t: True)
        return {x["text"]: x["note"] for x in TN.differences(self.k, aufgaben.scan(self.v, CFG), self.v)}

    def t(self, text):
        return next(x for x in server.tasks.rows(self.k, True, bin=True) if x["text"] == text)

    def tid(self, text):
        return "A-%d" % self.t(text)["nr"]

    def do(self, op, _task, **data):
        cfg = dict(CFG, vault_path=str(self.v))
        return server.kern_do(cfg, {"op": op, "typ": "aufgabe", "id": self.tid(_task) if _task else "", "data": data, "vorher": {}})

    def test_new_line_becomes_a_task(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] #zusage an [[Erika Musterfrau]] Bericht senden ⏳ 2026-12-29 📅 2026-12-31\n- [ ] #zusage von [[Erika Musterfrau]] Zahlen liefern\n- [ ] Mit [[Erika Musterfrau]] sprechen\n")
        self.assertEqual(self.lauf(), {})
        a, b, c_ = self.t("Bericht senden"), self.t("Zahlen liefern"), self.t("Mit Erika Musterfrau sprechen")
        self.assertEqual((a["projekt"], a["frist"], a["geplant"], a["status"], server.tasks.names(a, "gets")), ("Strategie", "2026-12-31", "2026-12-29", "offen", ["Erika Musterfrau"]))
        self.assertEqual((b["status"], server.tasks.names(b, "does"), server.tasks.names(c_, "about")), ("wartet", ["Erika Musterfrau"], ["Erika Musterfrau"]))
        text = p.read_text("utf-8")
        for x in (a, b, c_):
            self.assertEqual(text.count("🆔 A-%d" % x["nr"]), 1)
        self.lauf()
        self.assertEqual(p.read_text("utf-8"), text)             # ein zweiter Lauf schreibt nichts

    def test_line_in_a_resting_note_only(self):
        self.notiz(A + "/! Strategie.md", "- [ ] Wird gerade getippt\n")
        r = server.tasks_note.read(self.v, CFG, self.k, quiet=60)
        self.assertEqual((r["new"], r["changed"]), ([], 0))

    def test_line_that_says_something_else_is_only_reported(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] Bericht prüfen 📅 2026-12-24\n- [ ] Raum buchen\n")
        self.lauf()
        old = p.read_text("utf-8")
        p.write_text(old.replace("- [ ] Bericht", "- [x] Bericht").replace("Raum buchen", "Großen Raum buchen"), encoding="utf-8")
        self.assertEqual(self.lauf(), {"Bericht prüfen": {"status": "erledigt"}, "Raum buchen": {"text": "Großen Raum buchen"}})
        self.assertEqual(self.t("Bericht prüfen")["status"], "offen")
        server.tasks_note.settle(self.v, CFG, self.k, self.tid("Bericht prüfen"), "task")
        server.tasks_note.settle(self.v, CFG, self.k, self.tid("Raum buchen"), "note")
        self.assertEqual((self.lauf(), p.read_text("utf-8")), ({}, old.replace("Raum buchen", "Großen Raum buchen")))
        p.write_text("", encoding="utf-8")                       # die Zeile ist weg, die Aufgabe bleibt
        self.assertEqual((self.lauf(), self.t("Bericht prüfen")["status"]), ({"Bericht prüfen": {"gone": "line"}, "Großen Raum buchen": {"gone": "line"}}, "offen"))
        server.tasks_note.settle(self.v, CFG, self.k, self.tid("Bericht prüfen"), "task")
        server.tasks_note.settle(self.v, CFG, self.k, self.tid("Großen Raum buchen"), "note")
        self.assertEqual((self.lauf(), "Bericht prüfen" in p.read_text("utf-8"), [r["text"] for r in server.tasks.rows(self.k)]), ({}, True, ["Bericht prüfen", "Vorhandene Aufgabe"]))
        q = self.notiz(A + "/Gespräche/Runde.md", "- [ ] Protokoll senden\n")
        self.lauf()
        q.unlink()                                               # die ganze Notiz ist weg
        self.assertEqual(self.lauf(), {"Protokoll senden": {"gone": "note"}})
        server.tasks_note.settle(self.v, CFG, self.k, self.tid("Protokoll senden"), "task")
        self.assertEqual((self.lauf(), "Protokoll senden" in p.read_text("utf-8")), ({}, True))

    def test_two_tasks_with_the_same_words_stay_two(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] Angebot einholen\n")
        self.lauf()
        q = "Tage/2026/2026-12/2026-12-24.md"
        self.notiz(q, "")
        server.tasks_note.add(self.v, CFG, self.k, {"text": "Angebot einholen"}, q)
        for _ in range(2):
            self.assertEqual(self.lauf(), {})
        self.assertEqual([("↪" in x, "- [ ] Angebot einholen 🆔" in x) for x in (p.read_text("utf-8"), (self.v / q).read_text("utf-8"))], [(False, True)] * 2)

    def test_line_that_lost_its_number_gets_it_back(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] Bericht prüfen\n")
        self.lauf()
        text = p.read_text("utf-8")
        p.write_text("- [ ] Bericht prüfen\n", encoding="utf-8")
        self.lauf()
        self.assertEqual(p.read_text("utf-8"), text)

    # ---- Jede Angabe überall gleich (Lücken aus dem Kreislauftest)
    def test_daily_abschnitt_bestimmt_das_projekt(self):
        self.notiz(T + "/2026-12-20.md", "## [[Strategie]]\n\n- [ ] Im Abschnitt des Projekts\n\n## Privat\n\n- [ ] Ohne Projekt\n- [ ] Plan zu [[Leitbild]] lesen\n- [ ] \n")
        self.lauf()
        self.assertEqual([self.t(x)["projekt"] or "" for x in ("Im Abschnitt des Projekts", "Ohne Projekt", "Plan zu Leitbild lesen")], ["Strategie", "", "Leitbild"])
        self.assertFalse([x for x in aufgaben.scan(self.v, CFG) if not x["text"].strip()])     # leeres Kästchen aus einer Vorlage

    def test_eigener_termin_merkt_fruehere_zeit(self):
        t = self.k.save("termin", {"titel": "Runde", "beginn": "2026-12-28T10:00", "ende": "2026-12-28T11:00"})
        self.k.save("termin", {"beginn": "2026-12-29T10:00", "ende": "2026-12-29T11:00"}, t)
        self.assertEqual([(x[1], x[2]) for x in self.k.termin_schluessel()], [("2026-12-29T10:00|Runde", ["2026-12-28T10:00|Runde"])])

    def test_termin_und_notiz_nur_bei_gleichem_titel(self):
        self.assertTrue(K.titel_gleich("Lenkungskreis Digitalisierung", "Lenkungskreis"))
        self.assertFalse(K.titel_gleich("Lenkungskreis", "Zahnarzt"))
        self.assertFalse(K.titel_gleich("", ""))

    def test_eingeplante_zeit(self):
        a = self.k.block_neu("2026-12-28", "10:00", "11:00", "Vorbereiten", "2026-12-29T10:00|Runde")
        self.assertEqual(self.k.block_neu("2026-12-28", "10:00", "11:00", "Vorbereiten"), a)     # kein zweites Mal
        self.sync(self.ev("2026-12-28T10:00", "Kundentermin", "o:1"))
        self.k.fuer_umziehen([("2026-12-29T10:00|Runde", "2026-12-30T10:00|Runde")])
        self.assertEqual([(b["title"], b["for_key"]) for b in self.k.bloecke()], [("Vorbereiten", "2026-12-30T10:00|Runde")])

    def test_kundenstatus_zieht_einmal_um(self):
        spaeter = (dt.date.today() + dt.timedelta(days=9)).isoformat()
        prj = self.k.rows("projekt")[0]
        server.state_update(lambda s: s.update(kunde_status={"Stadt Musterstadt": "ruht", "Anderer Vault": "ruht"}, kunde_ruhig=[], namen={"n": {}}, wp_pinned=[prj["name"], "Fremdes Projekt"]))
        server.names_to_ids(self.v, self.k)
        self.assertEqual(self.k.get("organisation", self.org)["kundenstatus"], "ruht")
        st = server.state_get()
        self.assertEqual((st["kunde_status"], st["wp_pinned"], "namen" in st, "kunde_ruhig" in st), ({"Anderer Vault": "ruht"}, [prj["id"], "Fremdes Projekt"], False, False))
        server.client_set(self.v, "Stadt Musterstadt", "kundenstatus", "")
        server.client_set(self.v, "Stadt Musterstadt", "wiedervorlage", spaeter)
        self.k.save("organisation", {"name": "Stadt Neustadt"}, self.org)
        self.k.save("projekt", {"name": "Neuer Name"}, prj["id"])
        st = server.named_state(self.v)
        self.assertEqual((st["kunde_status"], st["kunde_wv"], st["wp_pinned"]), ({}, {"Stadt Neustadt": spaeter}, ["Neuer Name"]))

    def test_frueherer_name_fuehrt_zum_eintrag(self):
        self.k.save("projekt", {"name": "Strategie 2031"}, self.p1)
        self.assertEqual(self.k.find("Strategie", "projekt")[1]["name"], "Strategie 2031")
        self.k.undo(self.k.protokoll()[0]["nr"])
        self.assertIsNone(self.k.find("Strategie 2031", "projekt")[1])
        self.assertEqual(self.k.hiess("Strategie 2031", "projekt"), "Strategie")
        self.assertEqual(self.k.hiess("Gibt es nicht", "projekt"), "")

    def test_aendern_in_einem_schritt_und_zurueck(self):
        p = self.notiz(A + "/! Strategie.md", "## Aufgaben\n\n- [ ] Bericht [[Alte Quelle|prüfen]] 📅 2026-12-24\n    - Unterpunkt\n- [ ] Bleibt\n")
        q = self.v / B / "! Leitbild.md"
        self.lauf()
        vor, n = (p.read_text("utf-8"), q.read_text("utf-8")), self.tid("Bericht prüfen")
        r = self.do("save", "Bericht prüfen", text="Bericht prüfen und senden", frist="2027-01-10", bekommt="Erika Musterfrau", projekt="Leitbild", spalte="arbeit")
        self.assertEqual(p.read_text("utf-8"), "## Aufgaben\n\n- [ ] Bleibt 🆔 %s\n" % self.tid("Bleibt"))
        self.assertIn("- [ ] #zusage an [[Erika Musterfrau]] Bericht [[Alte Quelle|prüfen]] und senden 📅 2027-01-10 🆔 %s\n    - Unterpunkt\n" % n, q.read_text("utf-8"))
        x = self.t("Bericht prüfen und senden")
        self.assertEqual((x["projekt"], x["frist"], x["status"]), ("Leitbild", "2027-01-10", "in Arbeit"))
        server.tasks_note.undo(self.v, CFG, self.k, r["undo"])
        self.assertEqual(sorted(p.read_text("utf-8").split("\n")), sorted(vor[0].split("\n")))         # am Ende des Abschnitts, mit ihrer Bemerkung
        self.assertNotIn(n, q.read_text("utf-8"))
        x = self.t("Bericht prüfen")
        self.assertEqual((x["projekt"], x["people"], x["frist"], x["status"]), ("Strategie", [], "2026-12-24", "offen"))

    def test_erledigen_oeffnen_loeschen(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] Bericht prüfen 📅 2026-12-24\n")
        self.lauf()
        n, text = self.tid("Bericht prüfen"), p.read_text("utf-8")
        self.do("save", "Bericht prüfen", status="erledigt")
        self.assertRegex(p.read_text("utf-8"), r"^- \[x\] Bericht prüfen 📅 2026-12-24 ✅ \d{4}-\d\d-\d\d 🆔 %s\n$" % n)
        self.do("save", "Bericht prüfen", status="offen")
        self.assertEqual(p.read_text("utf-8"), text)
        self.do("delete", "Bericht prüfen")
        self.assertEqual((p.read_text("utf-8").strip(), bool(self.t("Bericht prüfen")["geloescht"])), ("", True))
        cfg = dict(CFG, vault_path=str(self.v))
        server.bin_undo(cfg, next(x["id"] for x in neu.trash_list(self.v, cfg) if x["label"].startswith("Aufgabe gelöscht")))          # aus dem Papierkorb: Zeile und Aufgabe sind wieder da
        self.assertEqual((p.read_text("utf-8"), self.t("Bericht prüfen")["geloescht"]), (text, None))

    def test_person_entfernen(self):
        p = self.notiz(A + "/! Strategie.md", "- [ ] #zusage an [[Erika Musterfrau]] Plan schicken\n")
        self.lauf()
        with self.assertRaises(c.Conflict):
            self.do("save", "Plan schicken", macht="Unbekannte Person")
        self.do("save", "Plan schicken", bekommt="")
        self.assertEqual(p.read_text("utf-8"), "- [ ] Plan schicken 🆔 %s\n" % self.tid("Plan schicken"))

    # ---- Umstellung, Prüfung, Sicherung
    def _followups(self, events, projekte=(("Strategie", A + "/! Strategie.md"),)):
        E = [dict({"title": t, "start": "2026-12-20T" + h, "end": "2026-12-20T" + h, "project": p, "meeting": True, "talk": False}) for t, h, p in events]
        c.find_followups(self.v, E, [{"name": n, "path": pf, "is_dir": True} for n, pf in projekte], "2026-12-14", "2026-12-21T08:00")
        return [Path((e.get("followup") or {"path": ""})["path"]).name for e in E]

    def test_followup_belongs_to_one_meeting(self):
        """Zwei Termine eines Projekts am selben Tag: Jeder findet nur seine eigene Gesprächsnotiz."""
        two = [("Rückblick Strategie", "09:00", "Strategie"), ("Abstimmung: Quellen/Daten", "11:00", "Strategie")]
        with mock.patch.object(c, "load_projects", lambda *a: [{"name": "Strategie", "is_dir": True, "dir": A}]):
            new = lambda title, start, project="Strategie": Path(c.create_followup(self.v, project, title, "2026-12-20", [], "", "2026-12-20T" + start)[0]).name
            self.notiz(A + "/! Strategie.md", "# Strategie\n")
            self.assertEqual(self._followups(two), ["", ""])
            first = new(*two[0][:2])
            self.assertEqual(self._followups(two), [first, ""])
            second = new(*two[1][:2])
            self.assertEqual(self._followups(two), [first, second])
            self.assertNotEqual(first, second)
            same = [("Sprechstunde", "09:00", "Strategie"), ("Sprechstunde", "14:00", "Strategie")]
            self._followups(same)
            late = new("Sprechstunde", "14:00")
            self.assertEqual(self._followups(same), ["", late])
            early = new("Sprechstunde", "09:00")
            self.assertEqual(self._followups(same), [early, late])
            self._followups([("Gespräch Erika Musterfrau", "10:00", None)])
            inbox = new("Gespräch Erika Musterfrau", "10:00", "")
            self.assertEqual(self._followups([("Gespräch Erika Musterfrau", "10:00", None)]), [inbox])
            self.assertEqual(self._followups([("Gespräch Erika Musterfrau", "10:00", "Strategie")]), [inbox])      # das Projekt kam erst später dazu

    def test_followup_of_older_notes(self):
        """Vorhandene Notizen mit eigenem Namen gelten weiter, wenn sie nur zu einem Termin gehören können."""
        self.notiz(A + "/Gespräche/2026-12-20 Notizen vom Vormittag.md", "x")
        one, two = ("Rückblick Strategie", "09:00", "Strategie"), ("Abstimmung Quellen", "11:00", "Strategie")
        self.assertEqual(self._followups([one]), ["2026-12-20 Notizen vom Vormittag.md"])
        self.assertEqual(self._followups([one, two]), ["", ""])
        self.notiz(A + "/Gespräche/2026-12-20 Abstimmung Quellen und Daten.md", "x")
        self.assertEqual(self._followups([one, two]), ["", "2026-12-20 Abstimmung Quellen und Daten.md"])

    def test_booked_person_and_client_stay(self):
        """Wer Stunden gebucht hat oder als Auftraggeber eingetragen ist, wird nicht gelöscht, auch nicht über das Zurücknehmen."""
        kim, org = self.k.save("person", {"name": "Kim Probe"}), self.k.save("organisation", {"name": "Institut Quer", "art": "partner"})
        pack = pp.save(self.k, "Strategie", "work_package", {"name": "Analyse"})
        pp.save(self.k, "Strategie", "time_entry", {"package_id": pack, "person_id": kim, "worked_on": "2026-12-01", "minutes": 60, "activity": "Beratung"})
        contract = pp.save(self.k, "Strategie", "contract", {"name": "Hauptauftrag", "client_id": org})
        nr = lambda rid: self.k.db.execute("SELECT nr FROM protokoll WHERE ref_id = ? ORDER BY nr LIMIT 1", (rid,)).fetchone()[0]
        for typ, rid, says in (("person", kim, "ehemalig"), ("organisation", org, "Auftrag Hauptauftrag")):
            with self.assertRaisesRegex(K.KernFehler, says):
                self.k.delete(typ, rid)
            with self.assertRaisesRegex(K.KernFehler, says):
                self.k.undo(nr(rid))
            self.assertFalse(self.k.get(typ, rid)["geloescht"])
        self.k.delete("person", kim, force=True)        # Bestand: so gelöscht vor 2.5.0
        self.assertEqual([e["person"] for e in pp.view(self.k, "Strategie")["entries"]], ["Kim Probe"])
        self.assertTrue(contract)

    def test_check_finds_every_reference(self):
        kim = self.k.save("person", {"name": "Kim Probe"})
        put = lambda t, d: pp.save(self.k, "Strategie", t, d)
        put("project_plan", {"contact_id": kim, "objective": "Ziel"})
        put("team_member", {"person_id": kim})
        put("indicator", {"goal_id": put("goal", {"text": "Zieltext"}), "name": "Quote", "collected_by": kim})
        self.k.delete("person", kim)
        found = [x for x in consistency.run(self.k) if x["art"] == "verweis"]
        self.assertEqual(len(found), 3, found)
        for x in found:
            t = x["tun"]
            consistency.clear_links(self.k) if t["op"] == "clear_links" else consistency.release(self.k, "Strategie", t["table"], t["id"], t["field"])
        self.assertEqual([x for x in consistency.run(self.k) if x["art"] == "verweis"], [])

    def test_meeting_title_keeps_all_characters(self):
        title = 'Jour fixe: Plan 2026/27 "Kern"? | <neu>'
        rid = self.k.save("termin", {"titel": title, "beginn": "2026-12-21T10:00"})
        self.assertEqual(self.k.get("termin", rid)["titel"], title)
        self.assertIn("Termine/2026/2026-12-21 1000 Jour fixe Plan 2026-27 Kern neu.md", self.k._want())
        self.k.block_neu("2026-12-23", "09:00", "10:30", 'Arbeitsblock: Strategie · Preis < 5 "neu"', "", "Strategie")
        self.assertEqual(self.k.bloecke()[0]["title"], 'Arbeitsblock Strategie · Preis < 5 "neu"')

    def test_link_into_the_void_in_the_text(self):
        """Verweise im Text auf jemanden, den es nicht mehr gibt, stehen in der Prüfung, Dateien und Notizen nicht."""
        self.notiz("Personen/Erika Musterfrau.md", "---\ntyp: person\n---\n# Erika Musterfrau\n")
        self.notiz("Inbox/Brain Dump.md", "---\ntyp: inbox\n---\n# Brain Dump\n")
        self.notiz(T + "/2026-12-20.md", "---\ntyp: daily\ndatum: 2026-12-20\n---\n# Tag\n\n## Notizen\n\nMit [[Erika Musterfrau]] und [[Jonas Weg]], siehe [[Plan.pdf]] und [[Brain Dump]].\nNoch einmal [[Jonas Weg|Jonas]].\n")
        self.assertEqual([(i["art"], i.get("target")) for i in daten.Index(self.v).issues if i["art"] == "leer" or i["text"].startswith("Unbekannter typ")], [("leer", "Jonas Weg")])

    def test_inbox_shows_names_to_clarify(self):
        self.notiz("Inbox/Klären.md", "---\ntyp: klaeren\n---\n# Klären\n\nNamen und Hinweise, die noch niemandem zugeordnet sind. Die App zeigt sie in der Inbox.\n- Wer ist [[Paula Probe]]?\n- [x] Schon klar\n")
        self.assertEqual(c.load_inbox(self.v)["klaeren"], ["- Wer ist Paula Probe?"])

    def test_zeitblock_gehoert_zum_projekt(self):
        self.k.save("organisation", {"name": "Stadt Probe", "art": "kunde"})
        pid = self.k.save("projekt", {"name": "Fahrplan", "kunde": "Stadt Probe"})
        rid = self.k.block_neu("2026-12-23", "09:00", "10:30", "Arbeitsblock: Fahrplan · Entwurf", "", "Fahrplan")
        self.assertEqual(self.k.get("termin", rid)["projekt_id"], pid)
        self.k.save("projekt", {"name": "Fahrplan 2030"}, pid)
        self.assertEqual(self.k.bloecke()[0]["title"], "Arbeitsblock Fahrplan 2030 · Entwurf")
        nr = self.k.db.execute("SELECT max(nr) FROM protokoll WHERE ref_id = ?", (pid,)).fetchone()[0]
        self.k.undo(nr)
        self.assertEqual(self.k.bloecke()[0]["title"], "Arbeitsblock Fahrplan · Entwurf")

    def test_aus_dem_archiv_in_die_fruehere_phase(self):
        self.k.save("organisation", {"name": "Stadt Probe", "art": "kunde"})
        pid = self.k.save("projekt", {"name": "Fahrplan", "phase": "Angebot", "kunde": "Stadt Probe"})
        self.k.save("projekt", {"phase": "abgeschlossen"}, pid)
        self.assertEqual(self.k.phase_vor_archiv(pid), "Angebot")

    def test_feiertage_sind_nicht_frei(self):
        tage = {(2026, 12, 25): "1. Weihnachtstag", (2027, 1, 1): "Neujahr", (2027, 3, 29): "Ostermontag", (2027, 5, 6): "Christi Himmelfahrt", (2026, 12, 24): ""}
        self.assertEqual({k: c.feiertag(dt.date(*k)) for k in tage}, tage)
        frei = {x["date"]: x["free_h"] for x in c.capacity([], dt.date(2099, 12, 24), {"workday_start": 8, "workday_end": 18})}
        self.assertEqual(frei.get("2099-12-25"), 0)
        self.assertGreater(frei["2099-12-24"], 0)

    def test_titel_behaelt_worttrennung(self):
        self.assertEqual([K.trenn(x) for x in ("Fahrplan/Budget", "Prüfung: A/B", "um 12:30", "A / B")],
                         ["Fahrplan-Budget", "Prüfung: A-B", "um 12-30", "A - B"])
        rid = self.k.save("projekt", {"name": "Fahrplan/Budget: Teil 2", "kunde": self.k.rows("organisation")[0]["name"]})
        self.assertEqual(self.k.get("projekt", rid)["name"], "Fahrplan-Budget Teil 2")

    def test_eingeplante_zeit_ist_nicht_frei(self):
        cfg, tag = {"workday_start": 8, "workday_end": 18}, dt.date(2099, 12, 21)
        frei = lambda s: c.capacity(neu.slots_als_termine(s), tag, cfg)[0]["free_h"]
        s = {"date": "2099-12-21", "start": "10:00", "end": "12:00", "title": "Probe", "status": "eingeplant"}
        self.assertEqual((frei([]), frei([s]), frei([dict(s, status="verworfen")])), (10, 8, 10))

    def test_vorschlag_am_termintag(self):
        tag = dt.date.today() + dt.timedelta(days=1)
        while tag.weekday() >= 5 or c.feiertag(tag):
            tag += dt.timedelta(days=1)
        iso = lambda h, d=tag: "%sT%02d:00:00" % (d.isoformat(), h)
        ev = lambda a, b, t, d=tag, **k: dict({"start": iso(a, d), "end": iso(b, d), "title": t, "allday": False, "busy": "BUSY", "follow": False,
                                               "meeting": True, "recurring": False}, **k)
        L, d = [ev(12, 14, "Workshop Probe", talk=True)], dt.date.today()
        while d < tag:
            L.append(ev(0, 23, "Belegt", d, meeting=False))
            d += dt.timedelta(days=1)
        p = next(x for x in neu.prepplan(L, dt.date.today(), {"workday_start": 8, "workday_end": 18}, []) if x["title"] == "Workshop Probe")
        self.assertTrue(p["suggest"])
        self.assertTrue(all(s["date"] == tag.isoformat() and s["end"] <= "12:00" for s in p["suggest"]), p["suggest"])

    def test_zusage_auf_morgen_verschiebt_die_frist(self):
        p = self.notiz(T + "/2026-12-22.md", "- [ ] #zusage an [[Erika Musterfrau]] Unterlagen senden 📅 2026-12-22 ⏳ 2026-12-22\n")
        self.lauf()
        raw = p.read_text("utf-8").strip()
        server.tasks_note.act(self.v, CFG, self.k, [{"raw": raw}], "tomorrow", dt.date(2026, 12, 22), True)
        x = self.t("Unterlagen senden")
        self.assertEqual((x["frist"], x["geplant"]), ("2026-12-23", ""))
        self.assertIn("📅 2026-12-23 🆔", p.read_text("utf-8"))

    def test_text_unter_windows_zeilenenden(self):
        rid = self.k.save("person", {"name": "Zara Beispiel", "notiz": "Alt"})
        self.k.mirror(trash=None)
        p = self.v / "Personen" / "Zara Beispiel.md"
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n") + "\r\nAus Obsidian.\r\n".encode("utf-8"))
        self.k.mirror(trash=None)
        self.assertEqual(self.k.get("person", rid)["notiz"], "Alt\n\nAus Obsidian.")

    def test_sicherung_ohne_geheimes(self):
        x = server.ohne_geheimes({"calendar_url": "https://example.org/geheim.ics", "app": {"user_name": "Alex", "unterwegs_url": "https://example.org", "hotkeys_on": True, "tokens": {"a": 1}},
                                  "kanban": {"map": {"Projekte/X.md|Kalender-URL prüfen": "arbeit"}}, "msgs": [{"text": "siehe https://example.org/a?k=1 heute"}]})
        self.assertEqual(x, {"calendar_url": "", "app": {"user_name": "Alex", "unterwegs_url": "", "hotkeys_on": True, "tokens": {}},
                             "kanban": {"map": {"Projekte/X.md|Kalender-URL prüfen": "arbeit"}}, "msgs": [{"text": "siehe [entfernt] heute"}]})

    def test_verweis_ersetzen(self):
        p = self.notiz(T + "/2026-12-20.md", "## [[Strategi]]\n[[Strategi|die Strategie]] und [[Strategien]]\n")
        workplace.wp_link_ersetzen(self.v, CFG, T + "/2026-12-20.md", "Strategi", "Strategie")
        self.assertEqual(p.read_text(encoding="utf-8"), "## [[Strategie]]\n[[Strategie|die Strategie]] und [[Strategien]]\n")

    def test_hinweis_zaehlt_wie_die_seite(self):
        """„In der Inbox liegen 38 Dinge“, die Inbox zeigte eine Datei: 37 Aufgaben ohne Datum waren mitgezählt."""
        tag = dt.date(2026, 12, 23)
        tasks = [{"id": str(i), "col": "inbox"} for i in range(37)]
        daten_ = lambda up, tk: {"eingang": {"voice": "", "braindump": [], "upload": ["x%d" % i for i in range(up)]}, "boardT": tk, "inbox": tk, "upload": up, "braindump": 0}
        L = {x["art"]: x for x in hinweis.kandidaten(daten_(1, tasks), tag)}
        self.assertNotIn("Inbox", L)
        self.assertTrue(L["Aufgaben"]["t"].startswith("37 "))
        more = dict(daten_(1, tasks), zusall=[{"id": "1", "mine": True, "raw": "a"}, {"id": "2", "mine": True, "raw": "b", "due": "2026-12-30"}, {"id": "3", "mine": False, "raw": "c"}],
                    packT=[{"id": "p", "due": ""}, {"id": "q", "due": "", "wait": True}])
        self.assertTrue(next(x for x in hinweis.kandidaten(more, tag) if x["art"] == "Aufgaben")["t"].startswith("39 "))          # as the board: own promises and packages too
        late = [{"id": "1", "mine": True, "raw": "a", "text": "Liefern", "person": "Alex Beispiel", "due": "2026-12-01"}]
        h = next(x for x in hinweis.kandidaten(dict(daten_(1, []), zusall=late), tag) if x["art"] == "Zusage")
        self.assertEqual((h["task"], h["act"][0]), ("", "promises"))          # a promise is a task already
        L = {x["art"]: x for x in hinweis.kandidaten(daten_(12, []), tag)}
        self.assertEqual((L["Inbox"]["t"], "Aufgaben" in L), ("In der Inbox liegen 12 Dinge", False))
        h = dict(L["Inbox"], date=tag.isoformat(), v=hinweis.V)
        self.assertEqual(hinweis.auffrischen(h, hinweis.kandidaten(daten_(23, []), tag))["t"], "In der Inbox liegen 23 Dinge")
        self.assertIsNone(hinweis.auffrischen(h, hinweis.kandidaten(daten_(1, []), tag)))

    def test_meldung_auf_dem_spickzettel_bleibt_aktuell(self):
        jetzt = dt.datetime(2026, 12, 23, 9, 0)
        z = lambda wer, tag: {"mine": True, "due": tag, "text": "Zahlen liefern", "person": wer}
        m = {"at": "2026-12-23T08:30", "title": "Zusagen: 2 heute fällig, 0 überfällig", "body": "· Zahlen liefern (an Anna Weber)", "action": "tasks", "id": "x", "art": "zusagen"}
        x = server.meldungen_aktuell([m], {"zusall": [z("Anna Webex", "2026-12-23")]}, jetzt)[0]
        self.assertEqual((x["title"], x["body"], x["id"]), ("Zusagen: 1 heute fällig, 0 überfällig", "· Zahlen liefern (an Anna Webex)", "x"))
        self.assertEqual(server.meldungen_aktuell([m], {"zusall": []}, jetzt), [])
        self.assertEqual(server.meldungen_aktuell([{"title": "Sicherung fertig"}], {}, jetzt), [{"title": "Sicherung fertig"}])


class OrganisationTags(Datenbank):
    """2.40.0: The user gives the tags. Found tags are suggestions, and a refused one does not come back."""
    def found(self):
        self.k.mirror(trash=lambda p, label: None)
        ix = daten.Index(self.v)
        return neu.organisation_tags(ix, ix.org_view("Organisationen/Stadt Musterstadt.md"), set())

    def last(self):
        return self.k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]

    def test_words_become_tags(self):
        for text, tag in (("#Smart City", "smart-city"), ("  Förderung ", "förderung"), ("a", ""), ("2026", ""), ("it/netz", "it/netz"), ("x; y", "x-y")):
            self.assertEqual(K.tag(text), tag)

    def test_suggestion_accept_refuse_undo(self):
        self.notiz("Tage/2026/2026-12/2026-12-10.md", "---\ntyp: daily\ndatum: 2026-12-10\n---\n# Tag\n\n## [[Stadt Musterstadt]]\n\nZu #Smart-City und #vergaberecht\n")
        self.assertEqual(self.found(), {"tags": [], "tag_hints": ["smart-city", "vergaberecht"]})
        self.k.change_tags(self.org, ["Smart City"], ["vergaberecht"])
        self.assertEqual(self.found(), {"tags": ["smart-city"], "tag_hints": []})
        self.k.undo(self.k.change_tags(self.org, [], ["smart-city"]))
        self.assertEqual(self.found(), {"tags": ["smart-city"], "tag_hints": []})
        self.k.change_tags(self.org, [], ["smart-city"])
        self.assertEqual(self.found(), {"tags": [], "tag_hints": []})
        with self.assertRaises(K.KernFehler):
            self.k.change_tags(self.org, ["#"])

    def test_form_replaces_the_list(self):
        self.k.save("organisation", {"tags": "Akquise, Smart City; #web-app"}, self.org)
        self.assertEqual(self.k.tags(self.org), ["akquise", "smart-city", "web-app"])
        self.k.save("organisation", {"tags": "akquise"}, self.org)
        self.assertEqual((self.k.tags(self.org), self.k.tags(self.org, 1)), (["akquise"], ["smart-city", "web-app"]))
        self.k.save("organisation", {"ort": "Nordstadt"}, self.org)
        self.assertEqual(self.k.tags(self.org), ["akquise"])

    def test_a_change_of_the_file_changes_nothing(self):
        self.k.change_tags(self.org, ["akquise"])
        self.found()
        f = self.v / "Organisationen/Stadt Musterstadt.md"
        self.assertIn('tags: ["akquise"]', f.read_text(encoding="utf-8"))
        f.write_text(f.read_text(encoding="utf-8").replace("akquise", "fremd"), encoding="utf-8")
        self.assertEqual(daten.organisation_tags(self.v)[self.org], {"set": ["akquise"], "refused": []})
        self.k.adopt()
        self.assertEqual(self.found()["tags"], ["akquise"])

    def test_merge_keeps_tags_and_goes_back(self):
        other = self.k.find("Landkreis Beispiel", "organisation")[1]["id"]
        self.k.change_tags(self.org, ["akquise"], ["netz"])
        self.k.change_tags(other, ["netz"], ["alt"])
        kept = self.k.merge_orgs("Stadt Musterstadt", "Landkreis Beispiel")
        self.assertEqual((self.k.tags(kept), self.k.tags(kept, 1)), (["akquise", "netz"], ["alt"]))
        self.k.undo(self.last())
        self.assertEqual((self.k.tags(self.org), self.k.tags(self.org, 1), self.k.tags(other), self.k.tags(other, 1)), (["akquise"], ["netz"], ["netz"], ["alt"]))

    def test_undo_of_an_entry_from_before_the_tags(self):
        self.k.save("organisation", {"ort": "Nordstadt"}, self.org)
        self.assertNotIn("_tags", self.k.db.execute("SELECT nachher FROM protokoll ORDER BY nr DESC").fetchone()[0])
        self.k.undo(self.last())
        self.assertEqual(self.k.get("organisation", self.org)["ort"], "")


class ProjectPlan(Basis):
    """2.1.16: project management. All fields in the database, readable copy in the project folder, undo for every step."""
    PLAN = A + "/Projektplan Strategie.md"

    def setUp(self):
        super().setUp()
        self.wp, c.WORKPLACE = c.WORKPLACE, True
        self.notiz(A + "/! Strategie.md", "---\ntyp: projekt\n---\n\n# Strategie\n\n## Aufgaben\n\n- [ ] Leitfaden entwerfen 🆔 A-1\n- [ ] Termin abstimmen 🆔 A-2\n")
        with K.Kern(self.v, create=True) as k:
            k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
            for n in ("Erika Musterfrau", "Alex Beispiel"):
                k.save("person", {"name": n, "organisation": "Stadt Musterstadt"})
            self.pid = k.save("projekt", {"name": "Strategie", "kunde": "Stadt Musterstadt", "phase": "Beauftragt"})
            k.db.execute("UPDATE projekt SET document_id = ? WHERE id = ?", (k.document(A + "/! Strategie.md"), self.pid))
        self.alt = server.load_cfg, server.STATE_PATH
        server.load_cfg = lambda: {"vault_path": str(self.v), "app": {}}
        server.STATE_PATH = self.v / "state-test.json"

    def tearDown(self):
        server.load_cfg, server.STATE_PATH = self.alt
        c.WORKPLACE = self.wp
        super().tearDown()

    def do(self, fn):
        return workplace.kern_write(self.v, CFG, fn)

    def save(self, table, data, rid=None):
        return self.do(lambda k: pp.save(k, "Strategie", table, data, rid))

    def view(self):
        return workplace.kern_read(self.v, lambda k: pp.view(k, "Strategie"))

    def test_status_saved_during_a_sync_stays(self):
        """A second sync that started earlier writes the old status into the note. That must not look like a change by hand."""
        self.do(lambda k: None)
        with K.Kern(self.v) as k:
            real = k.project_frontmatter

            def late(pid):
                head = real(pid)
                with K.Kern(self.v) as other:
                    other.save("projekt", {"phase": "In Arbeit"}, pid)
                return head
            k.project_frontmatter = late
            workplace.kern_sync(self.v, CFG, k)
        self.do(lambda k: None)
        self.assertEqual(workplace.kern_read(self.v, lambda k: k.get("projekt", self.pid)["phase"]), "In Arbeit")

    def undo(self):
        def act(k):
            nr = next(x["nr"] for x in k.protokoll(50) if x["geht"] and not x["zurueck"] and x["typ"] == pp.LOG_TYPE)
            seen = server.tasks_note.look(k)
            k.undo(nr)
            server.tasks_note.catch_up(self.v, CFG, k, seen)          # as the server does
        return self.do(act)

    def text(self):
        return (self.v / self.PLAN).read_text(encoding="utf-8")

    def numbers(self):
        self.do(lambda k: server.tasks_note.read(self.v, CFG, k, quiet=0, own=lambda t: True))

    @contextlib.contextmanager
    def windows_limit(self, room):
        """Moves and renames fail as on Windows when the target path is longer than the vault path plus room."""
        limit = len(str(self.v)) + room
        real_move, real_rename = shutil.move, Path.rename

        def check(dst):
            if len(str(dst)) > limit:
                raise FileNotFoundError(3, "Das System kann den angegebenen Pfad nicht finden", str(dst))

        def move(src, dst):
            check(dst)
            return real_move(src, dst)

        def rename(src, dst):
            check(dst)
            return real_rename(src, dst)
        with mock.patch.object(shutil, "move", move), mock.patch.object(Path, "rename", rename), mock.patch.object(workplace, "PATH_MAX", limit, create=True):
            yield limit

    def bins(self):
        base = self.v / neu.trash_rel(CFG)
        return sorted(base.iterdir()) if base.is_dir() else []

    def test_long_path_still_reaches_the_bin(self):
        """The plan file of a project without a plan could not be moved, its path in the bin was too long.
        Every sync then left one more empty entry."""
        pkg = self.save("work_package", {"name": "Probe"})
        with self.windows_limit(115):
            self.do(lambda k: pp.remove(k, "Strategie", "work_package", pkg))
            for _ in range(3):
                self.do(lambda k: None)
            self.assertFalse((self.v / self.PLAN).exists())
            self.assertEqual(len(self.bins()), 1)
            rec = json.loads((self.bins()[0] / "undo.json").read_text(encoding="utf-8"))
            self.assertEqual([m["from"] for m in rec["moved"]], [self.PLAN])
            neu.trash_undo(self.v, CFG, self.bins()[0].name)
        self.assertTrue((self.v / self.PLAN).is_file())

    def test_a_file_that_cannot_be_moved_leaves_no_entry(self):
        """One locked file: a notice, no empty entry in the bin, and all other files are still written."""
        pkg = self.save("work_package", {"name": "Probe"})
        person = self.v / "Personen/Alex Beispiel.md"
        person.unlink()

        def locked(src, dst):
            shutil.copy2(src, dst)
            raise PermissionError(13, "Zugriff verweigert", str(src))
        with mock.patch.object(shutil, "move", locked):
            self.do(lambda k: pp.remove(k, "Strategie", "work_package", pkg))
            for _ in range(3):
                self.do(lambda k: None)
            self.assertEqual(self.bins(), [])
            self.assertTrue((self.v / self.PLAN).is_file())
            self.assertTrue(person.is_file())
            told = [n["text"] for n in workplace.kern_read(self.v, lambda k: k.hinweise()) if "in den Papierkorb legen" in n["text"]]
            self.assertEqual(len(told), 1)
        self.do(lambda k: None)         # free again: the next sync clears it away
        self.assertFalse((self.v / self.PLAN).exists())
        self.assertEqual(len(self.bins()), 1)

    def test_folder_with_long_names_can_be_restored(self):
        """Deleting a folder moved it, then failed at a note inside with a long path. The entry was missing, nothing could be put back."""
        rel = A + "/Dokumente/" + "lang " * 12 + "x.md"
        self.notiz(rel, "Text")
        with self.windows_limit(100):
            res = workplace.trash_move(self.v, CFG, A + "/Dokumente", "Weg")
            self.assertFalse((self.v / rel).exists())
            neu.trash_undo(self.v, CFG, res["trash"])
        self.assertEqual((self.v / rel).read_text(encoding="utf-8"), "Text")

    def test_no_file_without_a_plan(self):
        self.do(lambda k: None)
        self.assertFalse((self.v / self.PLAN).exists())
        self.assertFalse(self.view()["exists"])

    def test_every_change_is_exported(self):
        m = self.save("milestone", {"name": "Zwischenbericht", "due_on": "2027-02-26"})
        a = self.save("work_package", {"name": "Interviews", "milestone_id": m, "responsible_id": "Erika Musterfrau", "planned_days": "2,5", "ends_on": "2027-02-12"})
        g = self.save("goal", {"text": "Alle Fachbereiche nutzen den Leitfaden", "packages": [a]})
        i = self.save("indicator", {"goal_id": g, "name": "Fachbereiche", "target": 8})
        self.save("measurement", {"indicator_id": i, "measured_on": "2027-03-01", "value": 3})
        t = self.text()
        for x in ("Zwischenbericht", "Interviews", "[[Erika Musterfrau]]", "2,5", "26.02.2027", "Alle Fachbereiche nutzen den Leitfaden", "typ: projektplan"):
            self.assertIn(x, t)
        self.save("work_package", {"name": "Interviews führen"}, a)
        self.assertIn("Interviews führen", self.text())
        self.assertIn("Erika Musterfrau", c.read(self.v / A / "! Strategie.md"))       # joined the project

    def test_measurement_keeps_its_value(self):
        """An emptied value is turned down by the rule, not by the database."""
        i = self.save("indicator", {"goal_id": self.save("goal", {"text": "Leitfaden nutzen"}), "name": "Fachbereiche", "target": 8})
        m = self.save("measurement", {"indicator_id": i, "measured_on": "2027-03-01", "value": 3})
        with self.assertRaisesRegex(Exception, "Bitte einen Wert eintragen"):
            self.save("measurement", {"value": ""}, m)
        self.save("measurement", {"note": "geprüft"}, m)
        self.save("measurement", {"value": 0}, m)

    def test_changed_by_hand_is_kept_in_the_trash(self):
        a = self.save("work_package", {"name": "Interviews"})
        p = self.v / self.PLAN
        p.write_text(self.text() + "\nVon Hand ergänzt\n", encoding="utf-8")
        self.save("work_package", {"planned_days": 2}, a)
        self.assertNotIn("Von Hand ergänzt", self.text())
        kept = [f for f in self.v.rglob("*") if f.is_file() and f != p and "Von Hand ergänzt" in f.read_text(encoding="utf-8", errors="ignore")]
        self.assertTrue(kept)

    def test_undo_step_by_step(self):
        self.save("work_package", {"name": "Interviews"})
        a = self.view()["packages"][0]["id"]
        self.save("work_package", {"status": "done"}, a)
        self.assertEqual(self.view()["packages"][0]["done_on"], dt.date.today().isoformat())
        self.undo()
        self.assertEqual((self.view()["packages"][0]["status"], self.view()["packages"][0]["done_on"]), ("open", None))
        self.do(lambda k: pp.remove(k, "Strategie", "work_package", a))
        self.assertEqual(self.view()["packages"], [])
        self.undo()
        self.assertEqual(len(self.view()["packages"]), 1)
        self.undo()
        self.assertEqual(self.view()["packages"], [])
        self.assertFalse((self.v / self.PLAN).exists())

    def test_undo_refuses_when_changed_since(self):
        a = self.save("work_package", {"name": "Interviews"})
        self.save("work_package", {"planned_days": 2}, a)
        with K.Kern(self.v) as k:
            nr = [x["nr"] for x in k.protokoll(50) if x["typ"] == pp.LOG_TYPE][-1]
            self.assertRaises(K.KernFehler, k.undo, nr)

    def test_milestone_follows_its_packages(self):
        m = self.save("milestone", {"name": "Bericht", "due_on": "2027-02-26"})
        a, b = [self.save("work_package", {"name": n, "milestone_id": m}) for n in ("Eins", "Zwei drei")]
        self.save("work_package", {"status": "done"}, a)
        self.assertIsNone(self.view()["milestones"][0]["reached_on"])
        self.save("work_package", {"status": "done"}, b)
        self.assertTrue(self.view()["milestones"][0]["reached_on"])
        self.save("work_package", {"status": "active"}, b)
        self.assertIsNone(self.view()["milestones"][0]["reached_on"])

    def test_moved_milestone_keeps_first_date(self):
        m = self.save("milestone", {"name": "Bericht", "due_on": "2027-02-26"})
        self.save("milestone", {"due_on": "2027-03-05"}, m)
        self.save("milestone", {"due_on": "2027-03-12"}, m)
        self.assertEqual(self.view()["milestones"][0]["original_due_on"], "2027-02-26")

    def test_no_circle_and_no_nonsense(self):
        a = self.save("work_package", {"name": "Eins"})
        b = self.save("work_package", {"name": "Zwei drei", "after": [a]})
        for data, rid in (({"after": [b]}, a), ({"planned_days": "viel"}, a), ({"planned_days": -1}, a), ({"starts_on": "2027-02-02", "ends_on": "2027-02-01"}, a),
                          ({"responsible_id": "Niemand Bekannt"}, a), ({"ends_on": "32.13."}, a), ({"name": " "}, a), ({"foo": 1}, a)):
            with self.subTest(data=data):
                self.assertRaises((K.KernFehler, c.Conflict), self.save, "work_package", data, rid)
        self.assertEqual(self.view()["packages"][0]["after"], [])

    def test_task_stays_in_its_note_and_counts_once(self):
        self.numbers()
        a = self.save("work_package", {"name": "Interviews"})
        self.do(lambda k: pp.link_task(k, "Strategie", "A-1", a))
        self.assertEqual([t["tid"] for t in self.view()["packages"][0]["tasks"]], ["A-1"])
        self.assertIn("Leitfaden entwerfen", self.text())
        rows = [r for r in aufgaben.scan(self.v, CFG) if "Leitfaden" in r["text"]]
        self.assertEqual(len(rows), 1)
        n = self.v / A / "! Strategie.md"
        self.do(lambda k: server.tasks_note.change(self.v, CFG, k, [("A-1", {"status": "erledigt"})]))
        self.assertIn("- [x] Leitfaden entwerfen", c.read(n))
        self.assertTrue(self.view()["packages"][0]["tasks"][0]["done"])
        self.assertIn("erledigt", next(l for l in self.text().split("\n") if "Leitfaden entwerfen" in l))
        self.assertTrue([x for x in self.view()["checks"] if x["kind"] == "finish"])
        self.do(lambda k: pp.remove(k, "Strategie", "work_package", a))
        self.assertIn("Leitfaden entwerfen", c.read(n))

    def test_merging_two_people_moves_the_plan(self):
        with K.Kern(self.v) as k:
            k.save("person", {"name": "Erika Mustermann"})
        a = self.save("work_package", {"name": "Interviews", "responsible_id": "Erika Mustermann"})
        self.save("team_member", {"person_id": "Erika Mustermann", "available_days": 5})
        with K.Kern(self.v) as k:
            k.zusammenfuehren(k.find("Erika Mustermann", "person")[1]["id"], k.find("Erika Musterfrau", "person")[1]["id"])
        v = self.view()
        self.assertEqual((v["packages"][0]["id"], v["packages"][0]["responsible"]), (a, "Erika Musterfrau"))
        self.assertEqual([p["available_days"] for p in v["people"] if p["name"] == "Erika Musterfrau"], [5])
        with K.Kern(self.v) as k:
            k.undo(next(x["nr"] for x in k.protokoll(20) if x["geht"] and not x["zurueck"]))
        self.assertEqual(self.view()["packages"][0]["responsible"], "Erika Mustermann")

    def test_person_in_use_is_not_deleted_silently(self):
        self.save("work_package", {"name": "Interviews", "responsible_id": "Erika Musterfrau"})
        with K.Kern(self.v) as k:
            self.assertRaises(K.KernFehler, k.delete, "person", k.find("Erika Musterfrau", "person")[1]["id"])

    def test_suggestions_change_nothing_until_accepted(self):
        def act(k):
            return pp.suggest(k, "Strategie", {"plan": {"objective": "Ein gemeinsamer Leitfaden"}, "milestones": [{"name": "Bericht", "due_on": "2027-02-26"}],
                                               "packages": [{"name": "Interviews", "milestone_id": "Bericht", "responsible_id": "Unbekannt Person", "planned_days": 3},
                                                            {"name": "Auswertung", "after": ["Interviews"], "ends_on": "kein Datum"}, {"name": ""}, "Unfug"],
                                               "goals": [{"text": "Leitfaden wird genutzt", "indicator": {"name": "Fachbereiche", "target": 8}}]}, "Inbox/Angebot.docx")
        ids = self.do(act)
        self.assertEqual(len(ids), 5)
        v = self.view()
        self.assertEqual((v["packages"], v["milestones"], v["goals"], len(v["suggestions"])), ([], [], [], 5))
        self.assertEqual(self.do(act), [])       # the same document twice: no second set
        self.do(lambda k: pp.accept(k, "Strategie", ids))
        v = self.view()
        self.assertEqual([p["name"] for p in v["packages"]], ["Interviews", "Auswertung"])
        self.assertEqual((v["packages"][1]["after"], v["packages"][0]["milestone_id"]), ([v["packages"][0]["id"]], v["milestones"][0]["id"]))
        self.assertEqual((v["plan"]["objective"], v["goals"][0]["indicators"][0]["target"], v["suggestions"]), ("Ein gemeinsamer Leitfaden", 8, []))
        self.undo()
        v = self.view()
        self.assertEqual((v["packages"], v["milestones"], v["goals"], len(v["suggestions"])), ([], [], [], 5))

    def test_offer_adds_up_and_a_kept_version_stays(self):
        m = self.save("milestone", {"name": "Bericht", "due_on": "2027-05-31", "payment_percent": 40})
        a = self.save("work_package", {"name": "Interviews", "planned_days": "2,5", "expenses_cents": 10000, "milestone_id": m})
        self.save("work_package", {"name": "Schulung", "planned_days": 4, "optional": True})
        self.save("project_plan", {"day_rate_cents": 90000, "vat_percent": 19, "billing_type": "fixed"})
        v = self.view()
        x = offer.costs(v)
        self.assertEqual((x["net"], x["vat"], x["gross"]), (235000, 44650, 279650))        # the optional package does not count
        self.assertEqual([p["sum"] for p in x["payments"]], [94000])
        o = offer.snapshot(v, {"name": "Alex Beispiel"}, 1)
        rid = self.do(lambda k: pp.add_version(k, "Strategie", "offer", o["number"], o, o["costs"]["net"]))
        self.assertEqual(self.do(lambda k: pp.set_version_status(k, "Strategie", rid, "accepted")) or "Beauftragt", "Beauftragt")
        with self.assertRaisesRegex(Exception, "Änderungen"):          # agreed: days change through a change request only
            self.save("work_package", {"planned_days": 5}, a)
        for name, days in (("Teil A", 3), ("Teil B", 2)):              # dividing the work is free
            self.save("work_package", {"name": name, "planned_days": days, "parent_id": a})
        v = self.view()
        self.assertEqual(self.do(lambda k: pp.version_content(k, "Strategie", rid))["content"]["costs"]["net"], 235000)
        self.assertEqual(v["offer"]["difference"]["days"], 2.5)

    def test_own_fee_stays_out_of_reports_and_pictures(self):
        a = self.save("work_package", {"name": "Interviews", "planned_days": 3, "status": "active"})
        self.save("project_plan", {"day_rate_cents": 98700, "client_budget_cents": 7654300})
        self.save("time_entry", {"package_id": a, "worked_on": "2026-12-01", "days": 1})
        self.save("evaluation", {"kind": "final", "goal_answer": "Ja", "economy_answer": "Angemessen"})
        v = self.view()
        report = offer.plain(project_reports.final_report(v, v["evaluations"][0], {"name": "Alex Beispiel"}, pp.reached))
        facts = json.dumps(workplace.kern_read(self.v, lambda k: pp.report(k, "Strategie")), ensure_ascii=False)
        picture = json.dumps(self.picture(), ensure_ascii=False)
        self.assertIn("Interviews", report)
        for text in (report, facts, picture):
            for secret in ("987", "Tagessatz", "day_rate"):
                self.assertNotIn(secret, text)
        self.assertNotIn("7654300", picture)            # the client's budget may appear in a report to the client, but not in the picture

    def picture(self, items=()):
        v = self.view()
        choice = workplace.kern_read(self.v, lambda k: pp.picture_choice(k, "Strategie"))
        return project_picture.build(v, {"items": list(items), "marks": []}, choice, [], today="2026-12-20")

    def test_log_entries_change_the_plan_only_on_request(self):
        c1 = self.save("log_entry", {"kind": "change", "text": "Zusätzlicher Workshop"})
        self.assertEqual(self.view()["packages"], [])
        self.do(lambda k: pp.change_to_package(k, "Strategie", c1))
        v = self.view()
        self.assertEqual([p["name"] for p in v["packages"]], ["Zusätzlicher Workshop"])
        self.assertEqual(v["log"][0]["status"], "closed")
        self.undo()
        self.assertEqual(self.view()["packages"], [])
        self.save("log_entry", {"kind": "decision", "text": "Betrieb klären", "due_on": "2027-02-01"})
        self.save("log_entry", {"kind": "decision", "text": "Pilot zuerst", "due_on": "2027-01-10"})
        self.assertEqual(self.view()["decision"]["text"], "Pilot zuerst")

    def test_picture_uses_strands_and_own_choices(self):
        lanes = {n: self.save("strand", {"name": n}) for n in ("Beteiligung", "Technik")}
        for n, s in (("Interviews", "Beteiligung"), ("Schnittstelle", "Technik"), ("Bericht", "Beteiligung")):
            self.save("work_package", {"name": n, "strand_id": lanes[s]})
        self.assertEqual([x[1] for x in self.picture()["lanes"]], ["Beteiligung", "Technik"])
        self.save("log_entry", {"kind": "risk", "text": "Heikel"})
        self.assertFalse(self.picture()["hints"][0]["shown"])            # only released points appear in the presentation
        self.do(lambda k: pp.assign_entry(k, "Strategie", "x", "Technik", True))
        self.assertEqual(workplace.kern_read(self.v, lambda k: pp.picture_choice(k, "Strategie")), {"x": {"strand": "Technik", "hidden": True}})
        self.undo()
        self.assertEqual(workplace.kern_read(self.v, lambda k: pp.picture_choice(k, "Strategie")), {})

    def test_same_number_in_another_spelling_is_no_conflict(self):
        for x in (60, 60.0, "60"):
            self.assertEqual(server.plan_value(x), server.plan_value(60))
        self.assertEqual(server.plan_value(None), server.plan_value(""))
        self.assertNotEqual(server.plan_value(60), server.plan_value(61))

    def test_plan_file_is_not_a_project_note(self):
        self.save("work_package", {"name": "Interviews"})
        P = c.load_projects(self.v, dt.date.today())
        self.assertEqual([(p["name"], p["path"]) for p in P], [("Strategie", A + "/! Strategie.md")])

    def test_goal_and_state_of_the_note_are_read_once(self):
        rel = A + "/! Strategie.md"
        pin = lambda: workplace.read_pin(c.read(self.v / rel))
        workplace.pin_save(self.v, CFG, rel, "Leitfaden für alle", "Kurz halten", "Erster Stand")
        with K.Kern(self.v) as k:
            k.db.execute("DELETE FROM meta WHERE k LIKE 'note_%'")       # a note nobody has read yet
            workplace.kern_sync(self.v, CFG, k)
        self.save("work_package", {"name": "Interviews"})
        self.assertEqual((self.view()["plan"]["objective"], self.view()["states"][0]["text"]), ("Leitfaden für alle", "Erster Stand"))
        self.undo()                                         # the goal came from the note: no obstacle, no loss
        self.assertEqual((self.view()["packages"], self.view()["plan"]["objective"]), ([], "Leitfaden für alle"))
        self.save("project_plan", {"objective": "Leitfaden für alle Bereiche"})
        self.do(lambda k: pp.set_state(k, pp.project_id(k, "Strategie"), "Zweiter Stand"))
        self.assertEqual(pin(), {"ziel": "Leitfaden für alle Bereiche", "kern": "Kurz halten", "notiz": "Zweiter Stand"})
        workplace.pin_save(self.v, CFG, rel, "Von Hand geändert", "Neuer Kern", "Von Hand")
        with K.Kern(self.v) as k:
            notes = workplace.kern_sync(self.v, CFG, k)
        self.assertIn("Ziel, Stand", "".join(n["text"] for n in notes))
        self.assertEqual(pin(), {"ziel": "Leitfaden für alle Bereiche", "kern": "Neuer Kern", "notiz": "Zweiter Stand"})
        self.assertTrue([f for f in self.v.rglob("*") if f.is_file() and "Von Hand geändert".encode() in f.read_bytes()])     # the version of the note is in the bin
        with K.Kern(self.v) as k:
            self.assertEqual(workplace.kern_sync(self.v, CFG, k), [])
            self.assertFalse(k.plans_stale())

    def test_suggestions_for_existing_entries_show_the_difference(self):
        a = self.save("work_package", {"name": "Interviews", "planned_days": 4})
        ids = self.do(lambda k: pp.suggest(k, "Strategie", {"packages": [{"name": "interviews", "planned_days": 6, "status": "done"}]}, "", "Aufnahme"))
        self.assertEqual(len(ids), 1)
        t = self.view()["suggestions"][0]["text"]
        self.assertIn("(bisher 4)", t)
        self.assertIn("fertig (bisher offen)", t)
        self.assertEqual(self.do(lambda k: pp.suggest(k, "Strategie", {"packages": [{"name": "Interviews", "planned_days": 4}]}, "", "Aufnahme")), [])       # nothing new
        self.do(lambda k: pp.accept(k, "Strategie", ids))
        self.assertEqual([(p["id"], p["planned_days"], p["status"]) for p in self.view()["packages"]], [(a, 6, "done")])

    def test_answer_of_the_ai_is_read_carefully(self):
        ok = plan_ai.parse('Gern.\nPROJEKTPLAN: {"packages": [{"name": "Interviews", "responsible": "Erika Musterfrau", "milestone": "Bericht"}], "milestones": "kein Feld"}')
        self.assertEqual([(p["name"], p["responsible_id"], p["milestone_id"]) for p in ok["packages"]], [("Interviews", "Erika Musterfrau", "Bericht")])
        for bad in ("", "Ich habe nichts gefunden.", "PROJEKTPLAN: {kaputt", "PROJEKTPLAN: [1, 2]"):
            with self.subTest(bad=bad):
                try:
                    r = plan_ai.parse(bad)
                except (ValueError, c.Conflict):
                    r = None
                self.assertFalse(r and any(r.values()))

    def test_goals_of_the_plan_reach_the_journey(self):
        g = self.save("goal", {"text": "Fachbereiche nutzen den Leitfaden"})
        i = self.save("indicator", {"goal_id": g, "name": "Fachbereiche", "baseline": 2, "target": 8})
        over = lambda: self.do(pp.journey)["Strategie"]["goals"]
        self.assertEqual([x["done"] for x in over()], [False])
        self.save("measurement", {"indicator_id": i, "value": 8, "measured_on": "2026-12-20"})
        self.assertEqual([x["done"] for x in over()], [True])
        self.assertFalse(pp.reached({"baseline": 10, "target": 3, "values": [{"value": 5}]}))        # should fall
        self.assertTrue(pp.reached({"baseline": 10, "target": 3, "values": [{"value": 2}]}))

    def test_plan_shows_in_the_interactive_views(self):
        import bilanz
        day = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
        a = self.save("milestone", {"name": "Konzept abgenommen", "due_on": day(-9), "reached_on": day(-8)})
        self.save("milestone", {"name": "Freigabe", "due_on": day(-2)})
        self.save("milestone", {"name": "Start", "due_on": day(20)})
        self.save("work_package", {"name": "Interviews", "status": "done"})
        self.save("work_package", {"name": "Bericht", "status": "active", "starts_on": day(5), "ends_on": day(9)})      # begun earlier than planned: stands at today
        self.save("work_package", {"name": "Schulung", "starts_on": day(-20), "ends_on": day(-4)})
        self.save("work_package", {"name": "Abschluss", "starts_on": day(10)})
        plan = self.do(pp.journey)["Strategie"]
        marks = lambda known={}: [(m[2], m[3], m[0], m[13]["state"]) for m in bilanz.plan_marks(0, plan, "Strategie", known, day(-100), day(0))]
        self.assertEqual(marks(), [("milestone", "Konzept abgenommen", day(-8), "done"), ("milestone", "Freigabe", day(-2), "late"), ("package", "Interviews", day(0), "done"),
                                   ("package", "Bericht", day(0), "active"), ("package", "Schulung", day(-4), "late")])
        key = bilanz.landmarks.key_of("plan " + a)
        self.assertNotIn("Konzept abgenommen", [m[1] for m in marks({key: {"mark": "hidden"}})])
        self.assertEqual(len(plan["milestones"]), 3)            # what is still ahead is for the telescope

    def test_subtasks_and_meetings_belong_to_a_package(self):
        self.numbers()
        a, b = self.save("work_package", {"name": "Interviews"}), self.save("work_package", {"name": "Bericht"})
        tasks = lambda i=0: [(t["tid"], t["parent"]) for t in self.view()["packages"][i]["tasks"]]
        link = lambda *x: self.do(lambda k: pp.link_task(k, "Strategie", *x))
        link("A-1", a)
        self.assertRaises(c.Conflict, link, "A-2", b, "A-1")                    # the task above stands in another package
        link("A-2", a, "A-1")
        self.assertEqual(tasks(), [("A-1", ""), ("A-2", "A-1")])
        self.assertIn("  - Unteraufgabe A-2", self.text())
        self.assertRaises(c.Conflict, link, "A-1", a, "A-2")                    # one level only
        link("A-1", b)
        self.assertEqual((tasks(0), tasks(1)), ([], [("A-1", ""), ("A-2", "A-1")]))
        link("A-1", "")
        self.assertEqual(tasks(1), [("A-2", "")])
        self.undo()
        self.assertEqual(tasks(1), [("A-1", ""), ("A-2", "A-1")])
        day = (dt.date.today() + dt.timedelta(days=9)).isoformat()
        t = self.do(lambda k: k.save("termin", {"titel": "Runde der Fachbereiche", "beginn": day + "T10:00", "projekt": "Strategie"}))
        other = self.do(lambda k: k.save("termin", {"titel": "Zahnarzt", "beginn": day}))
        self.assertEqual([x["id"] for x in self.view()["meetings"]], [t])
        meet = lambda *x: self.do(lambda k: pp.link_meeting(k, "Strategie", *x))
        self.assertEqual([x["id"] for x in self.do(lambda k: pp.meetings_of_keys(k, {day + "T00:00|Zahnarzt"}))], [other])       # recognised by the app
        far = self.do(lambda k: k.save("projekt", {"name": "Anderes Projekt", "kunde": "Stadt Musterstadt", "phase": "Beauftragt"}))
        self.do(lambda k: k.save("termin", {"titel": "Zahnarzt", "beginn": day, "projekt": "Anderes Projekt"}, other))
        self.assertTrue(far)
        self.assertRaises(c.Conflict, meet, other, a)
        meet(t, a)
        v = self.view()
        self.assertEqual(([x["id"] for x in v["packages"][0]["meetings"]], v["meetings"]), ([t], []))
        self.assertIn("10:00 Uhr: Runde der Fachbereiche", self.text())
        self.assertEqual(list(workplace.kern_read(self.v, lambda k: pp.short(k, "Strategie"))["meetings"].values()), ["Interviews"])
        self.do(lambda k: pp.remove(k, "Strategie", "work_package", a))
        self.assertEqual([x["id"] for x in self.view()["meetings"]], [t])
        self.undo()
        self.assertEqual([x["id"] for x in self.view()["packages"][0]["meetings"]], [t])

    def test_tasks_of_an_offer_come_with_the_package(self):
        note = self.v / A / "! Strategie.md"
        self.numbers()
        act = lambda **x: server.plan_act(server.load_cfg(), dict(x, project="Strategie"))
        found = {"packages": [{"name": "Interviews", "tasks": [{"text": "Personen einladen", "due": "2027-02-20", "subtasks": ["Liste abstimmen", "Text schreiben"]}, "Leitfaden entwerfen", {"text": 7}]}]}
        self.do(lambda k: pp.suggest(k, "Strategie", plan_ai.parse("PROJEKTPLAN: " + json.dumps(found)), "", "Aufnahme"))
        S = self.view()["suggestions"]
        self.assertEqual([x["target_table"] for x in S], ["work_package", "aufgabe", "aufgabe"])           # the project already has the second task, it only joins the package
        self.assertIn("Unteraufgaben: Liste abstimmen, Text schreiben", S[1]["text"])
        self.assertNotIn("Personen einladen", c.read(note))
        self.assertRaises(c.Conflict, act, op="accept", ids=[S[1]["id"]])                      # without its package there is no place for it
        self.assertNotIn("Personen einladen", c.read(note))
        v = act(op="accept", ids=[x["id"] for x in S])
        T = v["packages"][0]["tasks"]
        self.assertEqual([(t["text"], bool(t["parent"])) for t in T], [("Personen einladen", False), ("Liste abstimmen", True), ("Text schreiben", True), ("Leitfaden entwerfen", False)])
        self.assertEqual((T[0]["due"], T[1]["parent"]), ("2027-02-20", T[0]["tid"]))
        for t in T:
            self.assertEqual(c.read(note).count(t["text"]), 1)
        self.undo()                                                                            # the lines of the tasks go with them
        act(op="accept", ids=[x["id"] for x in S])
        self.assertEqual((c.read(note).count("Personen einladen"), len(self.view()["packages"][0]["tasks"])), (1, 4))
        self.assertEqual(self.do(lambda k: pp.suggest(k, "Strategie", plan_ai.parse("PROJEKTPLAN: " + json.dumps(found)), "", "Aufnahme")), [])

    def fill(self, found, **more):
        return self.do(lambda k: pp.suggest(k, "Strategie", plan_ai.parse("PROJEKTPLAN: " + json.dumps(found)), "", "Aus Notizen", ("Projektnotiz",), ("Alex Beispiel",), True, **more))

    def test_filling_uses_the_tasks_that_exist(self):
        self.numbers()
        old = workplace.kern_read(self.v, lambda k: [t for t in server.tasks.rows(k) if t["text"] == "Leitfaden entwerfen"][0])
        found = {"packages": [{"name": "Interviews", "strand": "Beteiligung", "tasks": ["Leitfaden entwerfen", {"text": "Liste der Personen beschaffen", "person": "Erika Musterfrau"}, {"text": "Räume buchen", "person": "Alex Beispiel"}]}],
                 "tasks": ["Leitfaden entwerfen", {"text": "Auftakt mit der Presse abstimmen", "strand": "beteiligung", "person": "Niemand Bekannt", "due": "2027-02-01"}]}
        self.fill(found)
        S = {x["payload"].get("text"): x for x in self.view()["suggestions"] if x["target_table"] == "aufgabe"}
        self.assertEqual(sorted(S), ["Auftakt mit der Presse abstimmen", "Leitfaden entwerfen", "Liste der Personen beschaffen", "Räume buchen"])
        self.assertEqual((S["Leitfaden entwerfen"]["payload"]["nr"], S["Leitfaden entwerfen"]["target_id"]), (old["nr"], None))
        self.assertEqual([S[x]["payload"].get("person") for x in ("Liste der Personen beschaffen", "Räume buchen", "Auftakt mit der Presse abstimmen")], ["Erika Musterfrau", None, None])
        self.assertEqual(self.fill(found), [])                                      # still waiting: nothing twice
        self.do(lambda k: pp.accept(k, "Strategie", [x["id"] for x in self.view()["suggestions"]]))
        v = self.view()
        self.assertEqual([t["text"] for t in v["packages"][0]["tasks"]], ["Leitfaden entwerfen", "Liste der Personen beschaffen", "Räume buchen"])
        self.assertEqual(([s["name"] for s in v["strands"]], v["packages"][0]["strand"]), (["Beteiligung"], "Beteiligung"))
        T = {t["text"]: t for t in workplace.kern_read(self.v, lambda k: server.tasks.rows(k, where="a.projekt_id = ?", args=(v["project"]["id"],)))}
        self.assertEqual((T["Leitfaden entwerfen"]["nr"], T["Leitfaden entwerfen"]["frist"]), (old["nr"], old["frist"]))
        self.assertEqual((server.tasks.names(T["Liste der Personen beschaffen"], "does"), T["Liste der Personen beschaffen"]["status"], server.tasks.is_mine(T["Räume buchen"])), (["Erika Musterfrau"], "wartet", True))
        self.assertEqual((T["Auftakt mit der Presse abstimmen"]["strand_id"], T["Auftakt mit der Presse abstimmen"]["frist"]), (v["strands"][0]["id"], "2027-02-01"))
        self.assertEqual(self.fill(found), [])
        self.undo()
        v = self.view()
        self.assertEqual((v["packages"], v["strands"], len(v["suggestions"])), ([], [], 5))
        self.assertIsNone(workplace.kern_read(self.v, lambda k: server.tasks.get(k, old["nr"]))["package_id"])

    def test_filling_keeps_what_is_finished_apart(self):
        self.numbers()
        found = {"strands": [{"name": "Vorstudie", "status": "done"}, {"name": "Technik", "status": "active"}],
                 "packages": [{"name": "Bericht zur Vorstudie", "status": "done", "strand": "Vorstudie"}, {"name": "Pilot", "strand": "Technik"}],
                 "log": [{"kind": "question", "text": "Leitfaden entwerfen", "status": "open"}, {"kind": "question", "text": "Wer betreibt den Pilot?", "status": "open"},
                         {"kind": "decision", "text": "Leitfaden entwerfen", "status": "closed", "date": "2026-11-16"}]}
        self.fill(found)
        S = self.view()["suggestions"]
        of = lambda t: [x["payload"] for x in S if x["target_table"] == t]
        self.assertEqual([x["name"] for x in of("strand")], ["Technik"])                                                                # an ended strand is not started again
        self.assertEqual([(x["name"], x.get("status"), x.get("strand")) for x in of("work_package")], [("Bericht zur Vorstudie", "done", None), ("Pilot", None, "Technik")])
        self.assertEqual([(x["kind"], x["text"]) for x in of("log_entry")], [("question", "Wer betreibt den Pilot?"), ("decision", "Leitfaden entwerfen")])     # the first question is a task already
        self.do(lambda k: pp.accept(k, "Strategie", [x["id"] for x in S]))
        v = self.view()
        self.assertEqual(([x["name"] for x in v["strands"]], [x["status"] for x in v["packages"]]), (["Technik"], ["done", "open"]))
        self.do(lambda k: pp.suggest(k, "Strategie", {"strands": [{"name": "Rückblick", "status": "done"}]}))                           # spoken: the user names it on purpose
        self.assertEqual([x["payload"]["name"] for x in self.view()["suggestions"]], ["Rückblick"])

    def test_filling_respects_a_no(self):
        found = {"packages": [{"name": "Interviews", "tasks": ["Personen einladen"]}], "milestones": [{"name": "Bericht", "due_on": "2027-02-26"}]}
        self.do(lambda k: pp.reject(k, "Strategie", self.fill(found)))
        found["packages"][0].update(result="Zwölf Gespräche", tasks=["Personen einladen", "Räume buchen"])
        found["milestones"][0]["due_on"] = "2027-03-01"
        self.fill(found)
        self.assertEqual([(x["target_table"], x["payload"].get("package")) for x in self.view()["suggestions"]], [("aufgabe", "")])        # only the new task, without the package nobody wanted
        self.do(lambda k: pp.suggest(k, "Strategie", {"milestones": [{"name": "Bericht", "due_on": "2027-02-26"}]}))                       # spoken: the user wants it now
        self.assertEqual(len(self.view()["suggestions"]), 2)

    def test_a_task_finished_meanwhile_does_not_hold_up_the_rest(self):
        self.numbers()
        self.fill({"packages": [{"name": "Interviews", "tasks": ["Leitfaden entwerfen"]}]})
        S = self.view()["suggestions"]
        self.do(lambda k: server.tasks.save(k, {"status": "erledigt"}, S[1]["payload"]["nr"]))
        self.do(lambda k: pp.accept(k, "Strategie", [x["id"] for x in S]))
        v = self.view()
        self.assertEqual(([p["name"] for p in v["packages"]], v["packages"][0]["tasks"], v["suggestions"]), (["Interviews"], [], []))

    def test_similar_tasks(self):
        L = [{"text": "Datenkatalog mit Fachbereich Umwelt abstimmen"}, {"text": "Workshop 1 mit der Verwaltung vorbereiten"}]
        same = lambda x: (pp._same_task(x, L) or {}).get("text")
        self.assertEqual(same("Datenkatalog mit dem Fachbereich Umwelt abstimmen"), L[0]["text"])
        self.assertEqual([same("Datenkatalog mit Fachbereich Soziales abstimmen"), same("Workshop 2 mit der Verwaltung vorbereiten"), same("Datenkatalog")], [None] * 3)

    def test_state_contract_and_people_out_of_the_notes(self):
        day = lambda n: (dt.date.today() - dt.timedelta(days=n)).isoformat()
        self.do(lambda k: pp.set_state(k, pp.project_id(k, "Strategie"), "Von Hand geschrieben.", day(5)))
        found = lambda n: {"state": {"text": "Der Pilot läuft seit Montag.", "date": day(n)}}
        self.assertEqual(self.fill(found(9)), [])                                   # older than what somebody wrote
        self.assertEqual(self.fill(found(5)), [])
        self.fill(dict(found(2), contract={"ordered_on": "2026-11-02", "ends_on": "irgendwann", "contact": "Erika Musterfrau", "note": "Sechs Workshops"},
                       people=[{"name": "Erika Musterfrau", "role": "Auftraggeberin", "side": "client"}, {"name": "Niemand Bekannt"}],
                       log=[{"kind": "decision", "status": "closed", "text": "Pilot mit drei Fachbereichen", "date": day(20)}]))
        S = self.view()["suggestions"]
        self.assertEqual([x["target_table"] for x in S if x["target_table"] != "team_member"], ["contract"] * 3 + ["log_entry", "current_state"])
        self.do(lambda k: pp.accept(k, "Strategie", [x["id"] for x in S]))
        v = self.view()
        self.assertEqual((v["states"][0]["text"], v["states"][0]["stated_on"], len(v["states"])), ("Der Pilot läuft seit Montag.", day(2), 2))
        self.assertEqual((v["contracts"][0]["ordered_on"], v["contracts"][0]["contact"], v["contracts"][0]["note"]), ("2026-11-02", "Erika Musterfrau", "Sechs Workshops"))
        self.assertEqual((v["facts_now"][0]["text"], v["facts_now"][0]["recorded_on"]), ("Pilot mit drei Fachbereichen", day(20)))
        self.assertIn("Erika Musterfrau", [x["name"] for x in v["people"]])
        self.undo()
        self.assertEqual((self.view()["states"][0]["text"], self.view()["facts_now"]), ("Von Hand geschrieben.", []))

    def test_filling_completes_roles_but_changes_none(self):
        found = {"people": [{"name": "Erika Musterfrau", "role": "Auftraggeberin", "side": "client"}]}
        self.do(lambda k: pp.save(k, "Strategie", "team_member", {"person_id": "Erika Musterfrau", "available_days": 5}))
        self.fill(found)
        S = self.view()["suggestions"]
        self.assertEqual([(x["target_table"], x["payload"]) for x in S], [("team_member", {"person_id": "Erika Musterfrau", "role": "Auftraggeberin", "side": "client"})])
        self.do(lambda k: pp.save(k, "Strategie", "team_member", {"person_id": "Erika Musterfrau", "role": "Projektleitung"}))        # entered meanwhile
        self.do(lambda k: pp.accept(k, "Strategie", [S[0]["id"]]))
        row = lambda: next({f: x[f] for f in ("role", "side", "available_days")} for x in self.view()["people"] if x["name"] == "Erika Musterfrau")
        self.assertEqual(row(), {"role": "Projektleitung", "side": "client", "available_days": 5})
        self.assertEqual(self.fill(found), [])

    def test_filling_completes_an_existing_plan(self):
        self.save("work_package", {"name": "Bestand sichern"})
        self.fill({"packages": [{"name": "Bestand sichern", "starts_on": "2027-01-01", "ends_on": "2027-01-31", "tasks": [{"text": "Laufende Vorhaben erheben"}, {"text": "Zuständigkeiten klären"}]}],
                   "milestones": [{"name": "Zuschlag (Ende Mai bis Anfang September)"}], "goals": [{"text": "Das Team wirbt mehr Mittel ein, als es kostet", "level": "outcome", "indicator": {"name": "Eingeworbene Mittel je Euro Teamkosten"}}]})
        while self.view()["suggestions"]:
            self.do(lambda k: pp.accept(k, "Strategie", [x["id"] for x in self.view()["suggestions"]]))
        v = self.view()
        self.assertEqual([(a["name"], a["starts_on"], a["ends_on"], sorted(t["text"] for t in a["tasks"])) for a in v["packages"]], [("Bestand sichern", "2027-01-01", "2027-01-31", ["Laufende Vorhaben erheben", "Zuständigkeiten klären"])])
        self.assertEqual([(m["name"], m["due_on"]) for m in v["milestones"]], [("Zuschlag (Ende Mai bis Anfang September)", None)])
        self.assertEqual([(g["text"], [i["name"] for i in g["indicators"]]) for g in v["goals"]], [("Das Team wirbt mehr Mittel ein, als es kostet", ["Eingeworbene Mittel je Euro Teamkosten"])])

    def test_filling_says_what_has_no_date(self):
        titles = ("2026-11-16, Auftakt", "2026-11-20, Nachlese", "2026-12-01, Nachlese")
        found = {"log": [{"kind": "decision", "status": "closed", "text": "Pilot mit drei Fachbereichen", "origin": "Auftakt"}, {"kind": "decision", "status": "closed", "text": "Bericht im Februar", "date": "2026-11-20", "origin": "Nachlese"}],
                 "state": {"text": "Der Pilot läuft seit Montag."}}
        self.do(lambda k: pp.set_state(k, pp.project_id(k, "Strategie"), "Von Hand geschrieben.", "2026-11-02"))
        self.do(lambda k: pp.suggest(k, "Strategie", plan_ai.parse("PROJEKTPLAN: " + json.dumps(found)), "", "Aus Notizen", titles, (), True))
        S = self.view()["suggestions"]
        self.assertEqual([x["target_table"] for x in S], ["log_entry", "log_entry"])                    # a state without a day does not replace the one with a day
        self.assertEqual(["ohne Datum" in x["text"] for x in S], [True, False])
        self.assertEqual([x["source_place"] for x in S], ["Aus Notizen · 2026-11-16, Auftakt", "Aus Notizen"])          # two sources of that name: none is named

    def test_a_note_without_a_day_gets_none(self):
        d = self.v / "Notizen"
        d.mkdir()
        for name, text in (("2026-11-16 Auftakt.md", "Text"), ("Rolle.md", "---\ntyp: notiz\ndatum: 2026-08-26\n---\nText"), ("Offen.md", "---\ntyp: notiz\n---\ndatum: 2026-08-26\n"), ("Leer.md", "")):
            (d / name).write_text(text, encoding="utf-8")
        self.assertEqual([server.project_fill._day_of(self.v, "Notizen/" + x) for x in ("2026-11-16 Auftakt.md", "Rolle.md", "Offen.md", "Leer.md")], ["2026-11-16", "2026-08-26", "", ""])

    def test_facts_for_documents_and_overview(self):
        self.assertEqual(self.do(lambda k: pp.report(k, "Strategie")), "")
        yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        m = self.save("milestone", {"name": "Zwischenbericht", "due_on": yesterday})
        self.save("work_package", {"name": "Interviews", "planned_days": 7.5, "result": "Zwölf Gespräche", "status": "done"})
        self.save("work_package", {"name": "Bericht", "planned_days": 2.5, "milestone_id": m, "responsible_id": "Erika Musterfrau"})
        self.save("project_plan", {"assumptions": "Nur intern"})
        self.do(lambda k: pp.save(k, "Strategie", "team_member", {"person_id": "Erika Musterfrau", "available_days": 13}))
        t = self.do(lambda k: pp.report(k, "Strategie"))
        for x in ("1 von 2 Arbeitspaketen fertig, 75 %", "„Zwischenbericht“", "überfällig", "Zwölf Gespräche"):
            self.assertIn(x, t)
        for x in ("Nur intern", "13", "7,5", "2,5"):                                           # never in a document for the client
            self.assertNotIn(x, t)
        o = self.do(pp.overview)["Strategie"]
        self.assertEqual((o["done"], o["packages"], o["share"], o["next"]["name"], o["late"]), (1, 2, 75, "Zwischenbericht", 1))
        self.assertEqual([(d, x["project"], x["reached"]) for d, L in server.plan_days(self.v).items() for x in L], [(yesterday, "Strategie", False)])

    def test_own_document_with_the_same_name_stays(self):
        self.notiz(self.PLAN, "# Mein eigener Plan\n")
        self.save("work_package", {"name": "Interviews"})
        self.assertEqual(self.text(), "# Mein eigener Plan\n")
        self.assertIn("Interviews", c.read(self.v / A / "Projektplan Strategie (Datenbank).md"))

    def test_command_line(self):
        import contextlib
        import io
        def run(*a):
            o = io.StringIO()
            with contextlib.redirect_stdout(o):
                self.assertEqual(K.main([str(self.v), "plan", *a]), 0)
            return o.getvalue()
        rid = run("neu", "Strategie", "work_package", '{"name": "Interviews", "planned_days": 3}').split()[-1]
        run("aendern", "Strategie", "work_package", rid, '{"status": "done"}')
        self.assertEqual(json.loads(run("zeigen", "Strategie"))["summary"]["share"], 100)
        self.assertIn("Interviews", self.text())


class NotesChangeNothing(ProjectPlan):
    """Fixed rule from 2.12.0: a change of a note, a file name or a folder outside work/place never changes the database. It only leads to a suggestion or a notice.
    These cases must not be weakened."""
    MAIN = A + "/! Strategie.md"
    TABLES = ("person", "organisation", "projekt", "termin", "aufgabe", "task_person", "zugehoerig", "team_member", "project_plan", "current_state", "topic", "source", "study", "finding", "topic_event", "organisation_tag")

    def setUp(self):
        super().setUp()
        self.numbers()
        self.do(lambda k: None)
        server.tasks_note.OWN.clear()

    def facts(self):
        def get(k):
            out = {t: [{f: v for f, v in dict(r).items() if f not in ("document_id", "geaendert", "changed")} for r in k.db.execute("SELECT * FROM %s ORDER BY 1, 2" % t)] for t in self.TABLES}
            return out
        return workplace.kern_read(self.v, get)

    def hints(self):
        return " ".join(n["text"] for n in workplace.kern_read(self.v, lambda k: k.hinweise()))

    def read(self, **kw):
        return workplace.kern_read(self.v, lambda k: server.tasks_note.read(self.v, CFG, k, quiet=0, **kw))

    def items(self, asks=()):
        return workplace.kern_read(self.v, lambda k: server.note_findings.open_items(self.v, k, asks))

    def test_uebernehmen_schreibt_in_die_datenbank(self):
        alt = (c.NEWS_FILE, c.EV_FILE)
        c.NEWS_FILE, c.EV_FILE = "System/Quellen.md", "System/Veranstaltungen.md"
        for n in (c.NEWS_FILE, c.EV_FILE):
            self.notiz(n, (Path(c.__file__).resolve().parent / "vorlagen/Vault/00 Cockpit" / Path(n).name).read_text(encoding="utf-8"))
        self.addCleanup(lambda: (setattr(c, "NEWS_FILE", alt[0]), setattr(c, "EV_FILE", alt[1])))
        portal = {"typ": "news", "name": "Portal", "url": "https://p.example.org/f", "art": "rss", "bezug": "Datenkultur"}
        with self.assertRaises(c.Conflict):         # vor dem Umzug stünde die Quelle sonst vor den alten
            server.quelle_uebernehmen(self.v, CFG, portal)
        server.sources_once(CFG, self.v)
        for d in (portal, {"typ": "event", "name": "Verband (Beispiel)", "url": "https://v.example.org/k.ics"}, {"typ": "thema", "name": "Datenkultur", "begriffe": ["Daten", "Kultur"]},
                  {"typ": "haus", "name": "Institut", "url": "https://i.example.org/", "herkunft": "statistik", "nutzen": ["foresight"], "sells": True, "uses": ["for_clients"]}):
            server.quelle_uebernehmen(self.v, CFG, d)
        L = {s["name"]: s for s in workplace.kern_read(self.v, server.source_list.listing)}
        uses = lambda n: [u for u in server.foresight_data.USES if L[n][u]]
        self.assertEqual((uses("Portal"), uses("Verband (Beispiel)"), uses("Institut")), (["for_news", "for_overview"], ["for_events"], ["for_clients"]), "Es gilt die Wahl des Nutzers")
        self.assertEqual((L["Institut"]["origin"], L["Institut"]["sells"], L["Portal"]["relation"]), ("statistics", 1, "Datenkultur"))
        self.assertEqual([t["name"] for t in quellen.terms(self.v)["themen"]], ["Datenkultur"])
        with self.assertRaises(c.Conflict):
            server.quelle_uebernehmen(self.v, CFG, portal)

    def test_notes_and_folders_make_no_topic(self):
        """Foresight counts in the notes. A heading, a folder or a file about a topic changes its number, never the topics, studies and findings."""
        import foresight_data as D
        self.do(lambda k: D.save(k, "topic", {"name": "Hafenlogistik"}))
        old = self.facts()
        p = self.v / "Projekte" / "Stadt Musterstadt" / "Kai" / "2026-05-01 Notiz.md"
        p.parent.mkdir(parents=True)
        p.write_text("---\nthema: Bienenzucht\n---\n# Thema: Kranführung\nStudie: 50 % " + "Hafenlogistik " * 4, encoding="utf-8")
        r = workplace.kern_read(self.v, lambda k: D.view(k, self.v, {}, 2031))
        self.assertEqual([(t["name"], t["counted"]["projects"][-1]) for t in r["topics"]], [("Hafenlogistik", 1)])
        self.assertEqual(self.facts(), old)

    def test_sources_come_out_of_the_notes_only_once(self):
        """The move reads Quellen.md and Veranstaltungen.md one time. After that a row added, changed or removed there changes nothing."""
        old = (c.NEWS_FILE, c.EV_FILE)
        c.NEWS_FILE, c.EV_FILE = "System/Quellen.md", "System/Veranstaltungen.md"
        self.addCleanup(lambda: (setattr(c, "NEWS_FILE", old[0]), setattr(c, "EV_FILE", old[1])))
        (self.v / "System").mkdir(exist_ok=True)
        news, ev = self.v / c.NEWS_FILE, self.v / c.EV_FILE
        news.write_text("## Medien\n\n| Quelle | Art | Adresse | Bezug | Status |\n|---|---|---|---|---|\n| Blatt | rss | https://a.example.org/f |  | aus |\n| Portal | rss | https://b.example.org/f |  |  |\n", encoding="utf-8")
        ev.write_text("## Feeds\n\n- Verband: https://c.example.org/k.ics\n", encoding="utf-8")
        server.sources_once(CFG, self.v)
        was = self.facts()
        self.assertEqual([(s["name"], s["for_news"], s["for_events"]) for s in was["source"]], sorted([("Blatt", 0, 0), ("Portal", 1, 0), ("Verband", 0, 1)], key=lambda x: [s["name"] for s in was["source"]].index(x[0])))
        self.assertTrue(list((self.v / "System").rglob("kern vor Umzug der Quellen*.db")), "Kopie der Datenbank fehlt")
        self.assertEqual(len(list((self.v / "System").rglob("*Quellen.txt"))), 1, "Kopie der Notiz fehlt")
        news.write_text(news.read_text(encoding="utf-8").replace("aus |", "geprüft |").replace("| Portal", "| Anders") + "| Neu | rss | https://d.example.org/f |  |  |\n", encoding="utf-8")
        ev.write_text("## Feeds\n\n- https://e.example.org/k.ics\n", encoding="utf-8")
        server.sources_once(CFG, self.v)
        workplace.kern_read(self.v, lambda k: server.events_posts.publish(self.v, k, "System", "System/Beiträge.md"))
        self.assertEqual(self.facts(), was)
        self.assertEqual([x["url"] for x in c.load_news_sources(self.v)], ["https://b.example.org/f"])
        self.assertNotIn("d.example.org", news.read_text(encoding="utf-8"))
        self.assertIn("https://c.example.org/k.ics", ev.read_text(encoding="utf-8"))

    def test_sources_wait_for_a_missing_note(self):
        """News were read before and the note is missing: it is probably not synced yet. The move must not count as done."""
        old = (c.NEWS_FILE, c.EV_FILE, c.NEWS_DB)
        c.NEWS_FILE, c.EV_FILE, c.NEWS_DB = "System/Quellen.md", "System/Veranstaltungen.md", self.v / "news.json"
        self.addCleanup(lambda: [setattr(c, n, x) for n, x in zip(("NEWS_FILE", "EV_FILE", "NEWS_DB"), old)])
        done = lambda: workplace.kern_read(self.v, server.source_list.taken)
        c.NEWS_DB.write_text("{}", encoding="utf-8")
        self.notiz(c.EV_FILE, "## Feeds\n\n- Verband: https://c.example.org/k.ics\n")
        server.sources_once(CFG, self.v)
        self.assertFalse(done())
        self.notiz(c.NEWS_FILE, "| Quelle | Art | Adresse |\n|---|---|---|\n| Portal | rss | https://b.example.org/f |\n")
        server.sources_once(CFG, self.v)
        self.assertTrue(done())
        self.assertEqual(sorted(s["name"] for s in workplace.kern_read(self.v, server.source_list.listing)), ["Portal", "Verband"])

    def test_sources_end_waiting(self):
        old = (c.NEWS_DB, server.SOURCES_WAIT)
        c.NEWS_DB, server.SOURCES_WAIT = self.v / "news.json", 0
        self.addCleanup(lambda: (setattr(c, "NEWS_DB", old[0]), setattr(server, "SOURCES_WAIT", old[1])))
        c.NEWS_DB.write_text("{}", encoding="utf-8")
        server.sources_once(CFG, self.v)
        self.assertTrue(workplace.kern_read(self.v, server.source_list.taken))

    def test_sources_over_the_server(self):
        cfg = dict(CFG, vault_path=str(self.v), app={})
        server.sources_once(cfg, self.v)
        act = lambda op, **q: server.source_act(cfg, self.v, op, q)
        get = lambda rid: next((s for s in workplace.kern_read(self.v, server.source_list.listing) if s["id"] == rid), None)
        rid = act("save", data={"name": "Institut Beispiel", "origin": "research", "website": "https://i.example.org/", "calendar_url": "webcal:" + "//i.example.org/k.ics"})["id"]
        self.assertEqual(get(rid)["calendar_url"], "https://i.example.org/k.ics")
        act("use", id=rid, use="for_clients", on=True)
        self.assertEqual(get(rid)["for_clients"], 1)
        for bad in (dict(id=rid, use="deleted", on=True), dict(id="src-fehlt", use="for_news", on=True)):
            with self.assertRaises(c.Conflict):
                act("use", **bad)
        with self.assertRaises(c.Conflict):
            act("save", data={"name": "institut beispiel"})
        find, server.quellenvorschlag.find = server.quellenvorschlag.find, lambda s, use: None if use == "for_events" else {"news_url": "https://i.example.org/f", "news_kind": "rss"}
        try:
            self.assertEqual(server.source_find(self.v, rid, "for_events"), {"found": True})
            self.assertTrue(server.source_find(self.v, rid, "for_news")["changed"])
        finally:
            server.quellenvorschlag.find = find
        self.assertEqual(get(rid)["news_url"], "https://i.example.org/f")
        L = [{"name": "Beispiel", "art": "rss", "url": "https://f.example.org/feed", "bezug": "Werkstatt"}] * 2
        self.assertEqual((server.sources_add(self.v, L), server.sources_add(self.v, L)), (1, 0))
        r = act("remove", id=rid)
        self.assertIsNone(get(rid))
        workplace.kern_read(self.v, lambda k: k.undo(r["undo"]))
        self.assertEqual(get(rid)["name"], "Institut Beispiel")

    def test_foresight_over_the_server(self):
        act = lambda **q: server.foresight_act(dict(CFG, vault_path=str(self.v), app={}), q)
        rid = act(op="save", table="topic", data={"name": "Hafenlogistik"})["id"]
        stu = act(op="save", table="study", data={"title": "Hafenstudie", "source": "Institut Muster"})["id"]
        with self.assertRaises(server.c.Conflict):
            act(op="save", table="study", data={"title": "", "source": "Ohne Studie"})
        self.assertEqual([(s["name"], s["for_foresight"], s["for_news"]) for s in act()["sources"]], [("Institut Muster", 1, 0)])
        act(op="switch", topic=rid, study=stu, off=True)
        r = act()
        self.assertEqual(([t["name"] for t in r["topics"]], r["off"], act(op="record", id=rid)["count"]), (["Hafenlogistik"], [{"topic_id": rid, "study_id": stu}], 0))
        nr = act(op="delete", table="topic", id=rid)["undo"]
        self.assertEqual(act()["topics"], [])
        workplace.kern_read(self.v, lambda k: k.undo(nr))
        self.assertEqual(len(act()["topics"]), 1)
        for bad in ({"op": "save", "table": "person", "data": {"name": "Kim Muster"}}, {"op": "delete", "table": "person", "id": "per-1"}, {"op": "weg"}):
            with self.assertRaises((server.c.Conflict, server.K.KernFehler)):
                act(**bad)

    def test_renamed_and_missing_project(self):
        old = self.facts()
        p = self.v / self.MAIN
        q = p.with_name("! Ganz anders.md")
        p.rename(q)
        self.do(lambda k: None)
        self.assertEqual(self.facts(), old)
        self.assertIn("umbenannt", self.hints())
        folder = q.parent
        folder.rename(folder.with_name("Umbenannter Ordner"))
        self.do(lambda k: None)
        self.assertEqual(self.facts(), old)
        import shutil
        shutil.rmtree(folder.with_name("Umbenannter Ordner"))
        self.do(lambda k: None)
        self.assertEqual(self.facts(), old)                      # früher galt das Projekt dann als gelöscht
        self.assertIn("fehlt", self.hints())
        self.assertFalse(folder.exists() or folder.with_name("Umbenannter Ordner").exists())

    def test_changed_head_and_file_names(self):
        old = self.facts()
        p = self.v / self.MAIN
        p.write_text(re.sub(r"(?m)^phase:.*$", "phase: Abgeschlossen", p.read_text("utf-8")).replace("Stadt Musterstadt", "Stadt Beispiel"), encoding="utf-8")
        f = self.v / "Personen" / "Erika Musterfrau.md"
        f.rename(f.with_name("Erika Beispiel.md"))
        f = self.v / "Organisationen" / "Stadt Musterstadt.md"
        f.rename(f.with_name("Stadt Beispiel.md"))
        self.do(lambda k: None)
        self.assertEqual(self.facts(), old)
        self.assertTrue((self.v / "Personen" / "Erika Musterfrau.md").is_file() and not (self.v / "Personen" / "Erika Beispiel.md").exists())
        self.assertIn("In work/place gilt weiter Erika Musterfrau", self.hints())

    def test_note_of_a_recorded_conversation(self):
        """Names, date, project and head of the note of a conversation are text. Only a click on a suggestion saves something."""
        C = server.conversation
        m = {"id": "g-20261201-100000", "title": "Runde", "created": "2026-12-01T10:00:00", "consent": "2026-12-01T10:00:00", "project": "Strategie", "people": ["Anna Weber"]}
        rel = C.write_note(self.v, m, [(0, 1, "Guten Morgen."), (5, 2, "Die Liste kommt bis Freitag.")], 10, True)
        self.do(lambda k: None)
        old = self.facts()
        f = self.v / rel
        t = f.read_text(encoding="utf-8")
        self.assertIn("Sprecher 1", t)
        f.write_text(t.replace("Sprecher 1", "Paul Unbekannt").replace("Anna Weber", "Ganz Anders").replace("2026-12-01", "2027-02-02").replace("Strategie", "Anderes Projekt"), encoding="utf-8")
        f.rename(f.with_name("2027-03-03 – Umbenannt.md"))
        self.do(lambda k: None)
        self.read()
        self.assertEqual(self.facts(), old)

    def test_new_line_is_a_question(self):
        old = self.facts()
        p = self.v / self.MAIN
        p.write_text(p.read_text("utf-8") + "\n- [ ] Von Hand ergänzt 📅 2027-01-29\n", encoding="utf-8")
        text = p.read_text("utf-8")
        r = self.read()
        self.assertEqual((r["new"], [t["text"] for t in r["asks"]], self.facts(), p.read_text("utf-8")), ([], ["Von Hand ergänzt"], old, text))
        x = self.items(r["asks"])[0]
        self.assertEqual((x["text"], x["frist"], x["projekt"]), ("Von Hand ergänzt", "2027-01-29", "Strategie"))
        workplace.kern_read(self.v, lambda k: server.task_match.answer_line(k, x, "rejected"))
        self.assertEqual(self.items(self.read()["asks"]), [])    # ein Nein kommt nicht wieder
        key = server.tasks_note.line_key(self.MAIN, "- [ ] Von Hand ergänzt")
        self.assertEqual(len(self.read(own=lambda t: server.tasks_note.line_key(t["path"], t["raw"]) == key)["new"]), 1)

    def test_copy_with_a_date_changes_nothing(self):
        old = self.facts()
        t = old["aufgabe"][0]
        self.notiz("Notizen/2026/2026-12/2026-12-22.md", "- [ ] %s 📅 2027-03-01\n" % t["text"])
        r = self.read()
        self.assertEqual((r["new"], self.facts()), ([], old))
        self.assertIn("📅 2027-03-01", (self.v / "Notizen/2026/2026-12/2026-12-22.md").read_text("utf-8"))

    def test_input_in_the_editor_counts(self):
        p = self.v / self.MAIN
        server.quellen._edit(self.v, CFG, self.MAIN, "Notiz bearbeitet", lambda L: L + ["- [ ] Im Editor geschrieben"])
        p.write_text(p.read_text("utf-8") + "\n- [ ] Von Hand ergänzt\n", encoding="utf-8")
        r = self.read(own=server.entered_here)
        self.assertEqual((len(r["new"]), [t["text"] for t in r["asks"]]), (1, ["Von Hand ergänzt"]))

    def test_only_jobs_with_input_count(self):
        J = lambda kind, payload="": server.input_job({"kind": kind, "payload": payload})
        self.assertEqual((J("diktat"), J("dateien"), J("routine", "sprachnotizen"), J("routine", "eingang")), (True,) * 4)
        self.assertEqual((J("routine", "morgenbriefing"), J("routine", "lagebriefing"), J("prep"), J("doc")), (False,) * 4)

    def test_what_the_ai_notices_waits_for_a_click(self):
        day = dt.date.today().isoformat()
        rel = "%s/%s/%s/%s.md" % (c.PATHS["daily"], day[:4], day[:7], day)
        self.notiz(rel, "# Tag\n\n## Unklar (bitte prüfen)\n\n- In work/place eintragen: [[! Strategie]], Ziel: Leitfaden bis Juni\n- In work/place eintragen: [[Strategie]], Status: Pausiert\n- In work/place eintragen: [[Strategie]], Beteiligte: Kim Muster\n")
        old = self.facts()
        L = {x["label"]: x for x in self.items()}
        self.assertEqual((sorted(L), self.facts()), (["Beteiligte", "Status", "Ziel"], old))
        self.assertEqual(L["Beteiligte"]["field"], "")
        self.do(lambda k: [server.note_findings.take_value(k, L[x]) for x in ("Ziel", "Status")])
        self.assertEqual([x["label"] for x in self.items()], ["Beteiligte"])
        self.assertTrue(self.facts()["projekt"][0]["paused"])


for _n in [x for x in dir(ProjectPlan) if x.startswith("test")]:          # only the set-up is shared, not the cases
    setattr(NotesChangeNothing, _n, None)


class Doppelte(Basis):
    """Ein beim Diktat falsch verstandener Name stand trotz „Entfernen“ weiter in den Kontakten: Entfernen löst nur die Zuordnung."""
    def setUp(self):
        super().setUp()
        self.k = K.Kern(self.v, create=True)
        s = self.k.save
        self.o = s("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
        self.o2 = s("organisation", {"name": "Verein Beispiel"})
        self.gut = s("person", {"name": "Erik Muhsam", "organisation": "Stadt Musterstadt", "funktion": "Leitung IT", "notiz": "Kennt sich aus."})
        self.falsch = s("person", {"name": "Erik Mussem", "notiz": "Aus dem Diktat.", "telefon": "0000 1"})
        self.p = s("projekt", {"name": "Strategie", "kunde": "Stadt Musterstadt"})
        self.p2 = s("projekt", {"name": "Leitbild", "kunde": "Stadt Musterstadt"})
        self.k.rolle("Strategie", "Erik Mussem", "Experte")
        self.k.link("Leitbild", "Erik Mussem")
        self.k.link("Leitbild", "Erik Muhsam")
        self.t = s("termin", {"titel": "Abstimmung", "beginn": "2026-12-28T10:00", "teilnehmende": ["Erik Mussem"]})

    def tearDown(self):
        self.k.close()
        super().tearDown()

    def stand(self):
        t = lambda q: [tuple(r) for r in self.k.db.execute(q)]
        return (t("SELECT id, name, email, notiz, geloescht IS NULL FROM person ORDER BY id"), t("SELECT * FROM team_member ORDER BY 1, 2"),
                t("SELECT * FROM teilnahme ORDER BY 1, 2"), t("SELECT * FROM alias ORDER BY 1, 3"), t("SELECT * FROM zugehoerig ORDER BY 1, 2"))

    def test_vorschlag_nur_fuer_wirklich_aehnliche(self):
        self.assertEqual([(a["name"], b["name"]) for a, b in self.k.doppelte()], [("Erik Mussem", "Erik Muhsam")])
        self.assertTrue(K.namen_aehnlich("Dr. Alex Beispiel", "Alex Beispiehl"))
        self.assertFalse(K.namen_aehnlich("Alex Beispiel", "Erika Beispiel", leer=True))
        self.assertFalse(K.namen_aehnlich("Katrin Schmitz", "Katrin Seifert", leer=False))

    def test_zusammenfuehren_nimmt_alles_mit(self):
        self.k.zusammenfuehren("Erik Mussem", "Erik Muhsam")
        self.assertEqual([p["name"] for p in self.k.rows("person")], ["Erik Muhsam"])
        g = self.k.get("person", self.gut)
        self.assertEqual((g["funktion"], g["telefon"], g["notiz"]), ("Leitung IT", "0000 1", "Kennt sich aus.\n\nAus dem Diktat."))
        for p in (self.p, self.p2):
            self.assertEqual(self.k.beteiligte(p), [self.gut])
        self.assertEqual(self.k.teilnehmende(self.t), [self.gut])
        self.assertEqual(self.k.find("Erik Mussem", "person")[1]["id"], self.gut, "der falsche Name führt zur richtigen Person")
        with self.assertRaises(K.KernFehler):
            self.k.save("person", {"name": "Erik Mussem"})

    def test_rueckgaengig_stellt_alles_her(self):
        vorher = self.stand()
        self.k.zusammenfuehren("Erik Mussem", "Erik Muhsam")
        self.k.undo(self.k.protokoll(1)[0]["nr"])
        self.assertEqual(self.stand(), vorher)

    def test_ki_legt_geloeschte_und_aehnliche_nicht_an(self):
        with self.assertRaises(K.KernFehler):
            self.k.neu_pruefen("Erik Mussam")
        self.k.delete("person", self.falsch)
        with self.assertRaises(K.KernFehler):
            self.k.neu_pruefen("Erik Mussem")
        self.k.neu_pruefen("Alex Beispiel")


class ContactGaps(Basis):
    """Shared by the tests of „Zu ergänzen“: a small database and the state file in memory."""
    def setUp(self):
        super().setUp()
        with K.Kern(self.v, create=True) as k:
            self.o = k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde", "ort": "Musterstadt", "website": "https://www.musterstadt.example.org"})
            self.a = k.save("person", {"name": "Alex Müller", "organisation": "Stadt Musterstadt", "funktion": "Referent"})
            self.b = k.save("person", {"name": "Erika Musterfrau"})
        self.cfg = {"vault_path": str(self.v), "app": {}}
        self.st = {}
        self.wp, c.WORKPLACE = c.WORKPLACE, True
        self.alt = (server.state_get, server.state_update, server.ui_refresh_soon, server.log_protocol)
        server.state_get, server.state_update = lambda: self.st, lambda f: f(self.st)
        server.ui_refresh_soon = server.log_protocol = lambda *a, **k: None
        self.pay = {"orgs": [], "people": [{"id": self.a}, {"id": self.b}]}

    def tearDown(self):
        server.state_get, server.state_update, server.ui_refresh_soon, server.log_protocol = self.alt
        c.WORKPLACE = self.wp
        super().tearDown()

    def antwort(self, **a):
        q = "https://www.musterstadt.example.org/team"
        return {self.a: {f: {"wert": w, "quelle": q, "hinweis": ""} for f, w in a.items()}}

    def offen(self):
        return {(x["daten"]["feld"], x["daten"]["wert"]) for x in self.st.get("vorschlaege", []) if x["status"] == "offen"}

    def person(self, i):
        with K.Kern(self.v) as k:
            return k.view("person", k.get("person", i))

    def gap(self, i, typ="person"):
        return next(x for x in server.luecken(self.cfg)[typ] if x["id"] == i)

    def row(self, i, data=None, typ="person", **more):
        r = server.luecken_save(self.cfg, {"rows": [dict({"typ": typ, "id": i, "data": data or {}}, **more)]})
        self.assertEqual(r["errors"], [])
        return r["fertig"][0]


class KontaktSuche(ContactGaps):
    """Kontakte im Internet prüfen: nur öffentliche Quellen, je Angabe ein Vorschlag, gespeichert erst nach dem Ja."""
    def test_nur_oeffentliche_quellen(self):
        ok = vorschlag.quelle_erlaubt
        self.assertTrue(ok("https://www.musterstadt.example.org/team"))
        for u in ("https://de.linkedin.com/in/x", "https://www.xing.com/profile/x", "https://rocketreach.co/x", "Impressum", "", "ftp://a.example.org"):
            self.assertFalse(ok(u), u)

    def test_nur_dienstliche_adressen_der_person(self):
        m = vorschlag.mail_passt
        self.assertTrue(m("a.mueller@example.org", "Alex Müller") and m("alex.muller@example.org", "Alex Müller") and m("beispiel-muster@example.org", "Eva Beispiel-Muster"))
        self.assertFalse(m("info@example.org", "Alex Müller") or m("alex.mueller@" + "web.de", "Alex Müller"))

    def test_antwort_lesen(self):
        t = 'Text STAMMDATEN: kaputt\nSTAMMDATEN: {"personen": [{"id": "per-1", "angaben": {"funktion": {"wert": "Leitung", "quelle": "https://a.example.org"}, "email": {"wert": "x@example.org"}}}, {"id": "per-2", "angaben": {}}]} Ende'
        r = vorschlag.parse_stamm(t)
        self.assertEqual((sorted(r), sorted(r["per-1"])), (["per-1", "per-2"], ["funktion"]))
        self.assertIsNone(vorschlag.parse_stamm("Leider nichts gefunden."))

    def test_nichts_wird_ohne_ja_gespeichert(self):
        n, leer = server.stamm_einordnen(self.cfg, self.antwort(funktion="Leitung Digitalisierung", email="alex.mueller@example.org", organisation="stadt musterstadt"), self.pay)
        self.assertEqual((n, leer), (2, 1))
        self.assertEqual(self.offen(), {("funktion", "Leitung Digitalisierung"), ("email", "alex.mueller@example.org")})
        self.assertEqual((self.person(self.a)["funktion"], self.person(self.a)["email"]), ("Referent", ""))
        self.assertIn(self.b, self.st["stamm_geprueft"])

    def test_uebernehmen_aendern_verwerfen(self):
        server.stamm_einordnen(self.cfg, self.antwort(funktion="Leitung Digitalisierung", email="alex.mueller@example.org"), self.pay)
        v = {x["daten"]["feld"]: x["id"] for x in self.st["vorschlaege"]}
        r = server.vs_set(self.cfg, {"ids": [v["funktion"]], "mode": "ok", "daten": {v["funktion"]: {"wert": "Leitung Digitales"}}})
        self.assertEqual((r["errors"], self.person(self.a)["funktion"]), ([], "Leitung Digitales"))
        server.vs_set(self.cfg, {"ids": [v["email"]], "mode": "no"})
        server.stamm_einordnen(self.cfg, self.antwort(email="alex.mueller@example.org"), self.pay)
        self.assertEqual((self.offen(), self.person(self.a)["email"]), (set(), ""), "Verworfenes kommt nicht wieder")

    def test_von_hand_geaendert_gilt(self):
        server.stamm_einordnen(self.cfg, self.antwort(funktion="Leitung Digitalisierung"), self.pay)
        with K.Kern(self.v) as k:
            k.save("person", {"funktion": "Amtsleitung"}, self.a)
        i = self.st["vorschlaege"][0]["id"]
        self.assertTrue(server.vs_set(self.cfg, {"ids": [i], "mode": "ok"})["errors"])
        self.assertEqual(self.person(self.a)["funktion"], "Amtsleitung")
        z = next(x for x in server.luecken(self.cfg)["person"] if x["id"] == self.a)
        self.assertEqual((z["vs"], self.st["vorschlaege"][0]["status"]), ([], "überholt"))

    def test_neue_organisation_nur_aus_vorschlag_oder_klar_neu(self):
        r = server.luecken_save(self.cfg, {"rows": [{"typ": "person", "id": self.b, "data": {"organisation": "Stadt Mustrstadt"}}]})
        self.assertIn("Stadt Musterstadt", r["errors"][0]["text"])
        r = server.luecken_save(self.cfg, {"rows": [{"typ": "person", "id": self.b, "data": {"organisation": "Verein Neuland", "email": "kaputt"}}]})
        self.assertTrue(r["errors"])
        with K.Kern(self.v) as k:
            self.assertIsNone(k.find("Verein Neuland")[1], "scheitert die Zeile, entsteht auch keine Organisation")
        r = server.luecken_save(self.cfg, {"rows": [{"typ": "person", "id": self.b, "data": {"organisation": "Verein Neuland"}}]})
        self.assertEqual((r["errors"], self.person(self.b)["organisation"]), ([], "Verein Neuland"))

    def test_passt_so_ohne_alle_angaben(self):
        before = self.person(self.b)
        self.assertEqual(self.row(self.b, accept=True)["accepted"]["fields"], ["organisation", "funktion", "email"])
        self.assertEqual(self.person(self.b), before, "Bestätigen ändert keine Angabe")
        self.assertEqual(self.gap(self.b)["accepted"]["fields"], ["organisation", "funktion", "email"])
        self.row(self.b, {"funktion": "Referentin"}, accept=True)
        self.assertEqual((self.person(self.b)["funktion"], self.gap(self.b)["accepted"]["fields"]), ("Referentin", ["organisation", "email"]))
        self.row(self.b, accept=False)
        self.assertEqual((self.gap(self.b)["accepted"], self.st["gaps_accepted"]), (None, {}))

    def test_passt_so_gilt_nur_fuer_bestaetigte_luecken(self):
        self.row(self.a, accept=True)                       # nur die E-Mail fehlt
        with K.Kern(self.v) as k:
            k.save("person", {"funktion": ""}, self.a)
        self.assertEqual(self.gap(self.a)["accepted"]["fields"], ["email"], "eine neue Lücke ist nicht bestätigt")
        with K.Kern(self.v) as k:
            n = {x["id"]: x["fehlt"] for _, x in server._stamm_stand(k, self.st["gaps_accepted"])}
        self.assertEqual((n[self.a], n[self.b]), (1, 3))

    def test_passt_so_und_neuer_vorschlag(self):
        self.row(self.a, accept=True)
        server.stamm_einordnen(self.cfg, self.antwort(email="alex.mueller@example.org", funktion="Leitung Digitales"), self.pay)
        z = self.gap(self.a)
        self.assertEqual(({v["feld"] for v in z["vs"]}, z["accepted"]["fields"]), ({"email", "funktion"}, ["email"]))
        self.row(self.a, accept=True, vs=[v["vs"] for v in z["vs"]])          # mit den alten Angaben bestätigt
        self.assertEqual((self.offen(), self.person(self.a)["funktion"]), (set(), "Referent"))
        server.stamm_einordnen(self.cfg, self.antwort(email="alex.mueller@example.org"), self.pay)
        self.assertEqual(self.offen(), set(), "Abgelehntes kommt nicht wieder")

    def test_passt_so_bei_organisation_und_projekt(self):
        with K.Kern(self.v) as k:
            o, p = k.save("organisation", {"name": "Verein Beispiel", "art": "kontakt"}), k.save("projekt", {"name": "Datenplattform", "phase": "Beauftragt", "kunde": "Stadt Musterstadt"})
        self.assertEqual(self.row(o, {"ort": "Musterstadt"}, "organisation", accept=True)["accepted"]["fields"], ["art", "kurz", "tags"])
        self.assertEqual(self.row(p, None, "projekt", accept=True)["accepted"]["fields"], ["beteiligte"])
        self.row(p, {"beteiligte": ["Alex Müller"]}, "projekt", accept=True)
        self.assertIsNone(self.gap(p, "projekt")["accepted"])
        self.assertTrue(server.luecken_save(self.cfg, {"rows": [{"typ": "person", "id": "gibt-es-nicht", "data": {}, "accept": True}]})["errors"])

    def test_kuerzel_ohne_ki(self):
        z = vorschlag.kurz_vorschlag
        self.assertEqual([z("Landkreis Beispiel"), z("Gemeinde Musterdorf"), z("Verband Kommunaler Dienste (VKD)"), z("Institut für Digitale Bildung")], ["LK Beispiel", "Musterdorf", "VKD", "IDB"])
        self.assertEqual(z("Landkreis Beispiel", ["LK Beispiel"]), "", "vergebene Kürzel werden nicht vorgeschlagen")


class GapsFromNotes(ContactGaps):
    """„Zu ergänzen“ from 2.42.0: the AI reads the notes, every value is a suggestion, and a changed note never changes the database."""
    def setUp(self):
        super().setUp()
        with K.Kern(self.v) as k:
            self.n = k.save("organisation", {"name": "Landkreis Beispiel", "art": "kontakt"})
            self.p = k.save("projekt", {"name": "Glasfaser Nord", "phase": "In Arbeit", "kunde": "Landkreis Beispiel"})
            k.mirror()
        self.note = self.v / "Tage" / "2026-12-01.md"
        self.note.parent.mkdir(parents=True, exist_ok=True)
        self.note.write_text("---\ntyp: daily\ndatum: 2026-12-01\n---\n\n## [[Landkreis Beispiel]] Abstimmung\n\nAuftrag zum Breitband erteilt, [[Erika Musterfrau]] ist Leitung Tiefbau, erika.musterfrau@example.org.\n\n## [[Glasfaser Nord]]\n\nTrasse mit Erika Musterfrau besprochen.\n", encoding="utf-8")
        plan = self.v / "Projekte" / "Glasfaser Nord" / "Glasfaser Nord.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text("---\ntyp: projekt\nid: %s\ntags: [tiefbau]\n---\n" % self.p, encoding="utf-8")
        self.last = c.LAST.get("ix")
        c.LAST["ix"] = self.index()

    def index(self):
        return server.daten.load(self.v)

    def tearDown(self):
        c.LAST["ix"] = self.last
        super().tearDown()

    def rows(self, **kw):
        return server.gaps_rows(self.cfg, "2026-01-01", **kw)

    def answer(self, d):
        L = self.rows()
        return server.gaps_store(self.cfg, "Text\nERGAENZT: " + json.dumps(d), {"rows": L, "known": {"tags": [], "orgs": ["Landkreis Beispiel", "Stadt Musterstadt"]}})

    def facts(self):
        with K.Kern(self.v) as k:
            return [k.view(t, r) for t in ("organisation", "person", "projekt") for r in k.rows(t)]

    V = lambda self, w, proof="Auftrag zum Breitband erteilt": {"wert": w, "beleg": proof}

    def test_was_die_ki_bekommt(self):
        L = {x["id"]: x for x in self.rows()}
        self.assertEqual(set(L[self.n]["want"]), {"art", "kurz", "ort", "tags"})
        self.assertIn("Breitband", L[self.n]["text"][0])
        self.assertNotIn("[[", server.gap_ideas.prompt(list(L.values()), {"tags": [], "orgs": []}).split("## Einträge")[1])
        self.assertIn("email", L[self.b]["want"])
        alt, server.conversation.closed_to_ai = server.conversation.closed_to_ai, lambda v: ["Tage/2026-12-01.md"]
        try:
            self.assertFalse([t for x in self.rows() for t in x["text"]], "Gesperrte Notizen gehen nicht an die KI")
        finally:
            server.conversation.closed_to_ai = alt

    def test_nur_vorschlaege_und_nur_belegtes(self):
        before = self.facts()
        n = self.answer({self.n: {"tags": self.V(["Breitband", "projekt"]), "art": self.V("kunde"), "ort": self.V("Irgendwo"), "kurz": self.V("LKX")},
                         self.b: {"email": self.V("erfunden.musterfrau@example.org"), "funktion": self.V("Leitung Tiefbau", ""), "organisation": self.V("Landkreis Beispiel")}})
        self.assertEqual(self.offen(), {("tags", "breitband"), ("art", "kunde"), ("funktion", "Leitung Tiefbau"), ("organisation", "Landkreis Beispiel")})
        self.assertEqual((n, self.facts()), (4, before), "Nichts steht ohne Ja in der Datenbank")
        self.assertFalse([x for x in self.rows() if x["id"] in (self.n, self.b)], "Gelesenes kommt nicht sofort wieder dran")
        self.assertIsNone(server.gaps_store(self.cfg, "Leider nichts.", {"rows": [], "known": {"orgs": []}}))

    def test_eine_geaenderte_notiz_aendert_nichts(self):
        before = self.facts()
        self.note.write_text(self.note.read_text(encoding="utf-8").replace("Tiefbau", "Hochbau").replace("Breitband", "Wasser"), encoding="utf-8")
        c.LAST["ix"] = self.index()
        self.rows()
        self.assertEqual((self.facts(), self.offen()), (before, set()))

    def test_tags_uebernehmen_ohne_den_herausgenommenen(self):
        self.answer({self.n: {"tags": self.V(["breitband", "smart-city"])}})
        z = self.gap(self.n, "organisation")
        self.assertEqual([(v["feld"], v["wert"], v["notes"]) for v in z["vs"]], [("tags", "breitband; smart-city", True)])
        self.row(self.n, {"tags": ["breitband"]}, "organisation", vs=[z["vs"][0]["vs"]], vorher={"tags": []})
        with K.Kern(self.v) as k:
            self.assertEqual((k.tags(self.n), k.tags(self.n, 1)), (["breitband"], ["smart-city"]))
        self.assertEqual((self.offen(), self.st.get("web_filled")), (set(), None), "Herkunft ist kein Fund aus dem Internet")

    def test_verworfene_tags_kommen_nicht_in_anderer_mischung(self):
        self.answer({self.n: {"tags": self.V(["breitband", "smart-city"])}})
        server.vs_set(self.cfg, {"ids": [self.st["vorschlaege"][0]["id"]], "mode": "no"})
        self.st["stamm_geprueft"] = {}
        self.answer({self.n: {"tags": self.V(["breitband", "wasserbau"])}})
        self.assertEqual(self.offen(), {("tags", "wasserbau")})

    def test_beziehung_uebernehmen(self):
        self.answer({self.n: {"art": self.V("kunde")}})
        self.assertEqual(server.vs_set(self.cfg, {"ids": [self.st["vorschlaege"][0]["id"]], "mode": "ok"})["errors"], [])
        with K.Kern(self.v) as k:
            self.assertEqual(k.get("organisation", self.n)["art"], "kunde")

    def test_beteiligte_nur_aus_der_datenbank(self):
        with K.Kern(self.v) as k:
            k.save("person", {"organisation": "Landkreis Beispiel"}, self.b)
        c.LAST["ix"] = self.index()
        self.assertEqual(next(x for x in self.rows() if x["id"] == self.p)["people"], ["Erika Musterfrau"])
        self.answer({self.p: {"beteiligte": self.V(["Erika Musterfrau", "Kim Erfunden"])}})
        self.assertEqual(self.offen(), {("beteiligte", "Erika Musterfrau")})
        z = self.gap(self.p, "projekt")
        self.row(self.p, {"beteiligte": ["Erika Musterfrau"]}, "projekt", vs=[z["vs"][0]["vs"]])
        self.assertEqual(self.gap(self.p, "projekt")["beteiligte"], ["Erika Musterfrau"])


class Quellenvorschlaege(Basis):
    HEUTE = "2026-12-23"

    def netz(self, seiten):
        def holen(url):
            if url not in seiten:
                raise OSError("404")
            return seiten[url]
        alt = qv._holen
        qv._holen = holen
        self.addCleanup(lambda: setattr(qv, "_holen", alt))

    def test_antwort_lesen(self):
        self.assertIsNone(qv.parse("Ich habe nichts gefunden."))
        self.assertIsNone(qv.parse("QUELLEN: {kaputt}"))
        r = qv.parse('Text\nQUELLEN: {"news": [{"name": "A", "url": "javascript:x"}, {"name": "B", "url": "https://b.example.org/f", "art": "exe"}, 7], '
                     '"suche": [{"begriff": "Stadt Musterstadt"}], "event": "x", "thema": [{"name": "T: *", "begriffe": ["ab", "Daten, Kultur"]}]}')
        self.assertEqual([(x["typ"], x["name"]) for x in r], [("news", "B"), ("news", "Google News: Stadt Musterstadt"), ("thema", "T")])
        self.assertEqual((r[0]["art"], r[2]["begriffe"]), ("web", ["Daten  Kultur"]))
        self.assertIn("q=%22Stadt+Musterstadt%22&", r[1]["url"])

    def test_nur_oeffentliche_adressen(self):
        for u in ("http://localhost/x", "http://127.0.0.1/x", "http://192.168.0.1/", "http://[::1]/", "http://fritz/", "http://nas.local/", "file:///etc/passwd", "ftp://example.org/"):
            self.assertFalse(qv.oeffentlich(u), u)
        self.assertTrue(qv.oeffentlich("https://1.1.1.1/"))

    def test_pruefung_laesst_unbrauchbares_weg(self):
        rss = lambda d: ("<?xml version='1.0'?><rss><item><title>M</title><pubDate>%s</pubDate></item></rss>" % d, "text/xml", "")
        ics = lambda d: "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;VALUE=DATE:%s\r\nSUMMARY:T\r\nEND:VEVENT\r\nEND:VCALENDAR" % d
        o = "https://www.example.org"
        self.netz({o + "/neu": rss("2026-12-20"), o + "/alt": rss("2024-01-01"), o + "/seite": ("<html></html>", "text/html", o + "/seite"),
                   o + "/termine": ('<a href="/k.ics">x</a>', "text/html", o + "/termine"), o + "/k.ics": (ics("20270110"), "text/calendar", ""), o + "/vorbei": (ics("20260110"), "text/calendar", "")})
        n = lambda typ, pfad, art="rss": {"typ": typ, "name": pfad, "url": o + pfad, "art": art, "bezug": "", "grund": ""}
        gut, raus = qv.pruefen([n("news", "/neu"), n("news", "/alt"), n("news", "/tot"), n("news", "/seite"), n("event", "/termine", "ics"), n("event", "/vorbei", "ics"), n("news", "/da")],
                               {qv.schluessel("http://example.org/da/")}, self.HEUTE)
        self.assertEqual([(x["name"], x["art"]) for x in gut], [("/neu", "rss"), ("/seite", "web"), ("/termine", "ics")])
        self.assertEqual((raus, gut[2]["url"], gut[2]["test"]), (3, o + "/k.ics", "1 kommender Termin"))

    def test_grundlage_ohne_personen_und_ehemalige(self):
        tag = dt.date.today().isoformat()
        data = {"kunden": [{"name": "Stadt Musterstadt", "proj": [{"name": "Strategie", "group": "active"}, {"name": "Fertig", "group": "done"}]}, {"name": "Altkunde"}],
                "dailyAll": [{"date": tag, "heads": ["Erika Musterfrau", "Datenkultur"], "tags": ["#foerderung"], "kontakte": ["Erika Musterfrau"]}] * 2}
        p = qv.profil(data, [{"name": "Beispiel-Fachportal", "news_url": "https://www.example.org/feed/"}], {"themen": [{"name": "Dein erstes Thema", "terms": ["Begriff"]}], "region": []}, {}, ["Altkunde"])
        self.assertEqual((p["kunden"], p["projekte"], sorted(p["notizen"]), p["quellen"], p["themen"]), (["Stadt Musterstadt"], ["Strategie (Stadt Musterstadt)"], ["Datenkultur", "foerderung"], [], []))
        self.assertNotIn("Erika", qv.prompt(p))


class Arbeitsbilanz(unittest.TestCase):
    """Einträge zählen nur mit festem Datum, Dokumente nur einmal je Version."""
    HEUTE = dt.date(2026, 1, 14)

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.v = Path(t.name)
        self.d = self.v / "Projekte" / "Stadt Musterstadt" / "Datenplattform"
        (self.d / "Dokumente" / "_Archiv").mkdir(parents=True)
        alt, wp = dict(c.LAST), c.WORKPLACE
        self.addCleanup(lambda: (c.LAST.clear(), c.LAST.update(alt), setattr(c, "WORKPLACE", wp)))
        rel = "Projekte/Stadt Musterstadt/Datenplattform"
        self.rel = rel + "/Datenplattform.md"
        c.LAST.update(projects=[{"name": "Datenplattform", "dir": rel, "path": self.rel, "is_dir": True, "kunde": "Stadt Musterstadt", "group": "active"}])

    def datei(self, name, tag):
        f = self.d / "Dokumente" / name
        f.write_bytes(b"x")
        z = dt.datetime.fromisoformat(tag + "T12:00").timestamp()
        os.utime(f, (z, z))

    def test_datum(self):
        self.assertEqual(bilanz.fest({}, "2026-01-02 Runde"), "2026-01-02")
        self.assertEqual(bilanz.fest({"datum": "2026-01-03"}, "Runde"), "2026-01-03")
        self.assertEqual(bilanz.fest({"datum": "2026-02-30"}, "Runde"), "")

    def office(self, name, who, saved, day="2026-01-13"):
        """A document that says who saved it last. day is the date of the file, as copying it would set it."""
        f = self.d / "Dokumente" / name
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("docProps/core.xml", '<cp:coreProperties xmlns:cp="a" xmlns:dcterms="b"><cp:lastModifiedBy>%s</cp:lastModifiedBy>'
                       '<dcterms:modified xsi:type="dcterms:W3CDTF">%sT12:00:00Z</dcterms:modified></cp:coreProperties>' % (who, saved))
        z = dt.datetime.fromisoformat(day + "T12:00").timestamp()
        os.utime(f, (z, z))

    def test_only_own_documents_count(self):
        """2.39.0 zeigte heruntergeladene PDFs als bearbeitet, weil das Änderungsdatum der Datei zählte."""
        self.assertEqual(bilanz.stamm("2026-01-02 Konzept V2"), bilanz.stamm("Konzept V3 final"))
        for n, t in (("Fremder Aufsatz.pdf", "2026-01-07"), ("2026-01-05 Bericht.pdf", "2026-01-05"), ("Ohne Angabe.docx", "2026-01-07"), ("Notiz.md", "2026-01-05")):
            self.datei(n, t)
        self.office("Konzept V1.docx", "Alex Beispiel", "2026-01-02")
        self.office("Konzept V2.docx", "Alex Beispiel, Beispiel &amp; Partner", "2026-01-05")
        self.office("Zahlen.xlsx", "Beispiel, Alex", "2026-01-03")
        self.office("~$Konzept V2.docx", "Alex Beispiel", "2026-01-05")
        self.office("_Archiv/Alt.docx", "Alex Beispiel", "2026-01-05")
        self.office("Von anderen.docx", "Erika Musterfrau", "2026-01-06")
        self.office("Leer.pptx", "", "2026-01-06")
        self.office("Von der App.docx", "", "2026-01-06")
        self.office("Morgen.docx", "Alex Beispiel", "2026-01-20")
        made = {self.rel.rsplit("/", 1)[0] + "/Dokumente/Von der App.docx": "2026-01-08"}
        L = bilanz.dokumente(self.v, c.LAST["projects"], "2024-01-01", "2026-01-14", ["Alex Beispiel"], made)
        self.assertEqual([(x["t"], x["d"]) for x in L], [("Von der App", "2026-01-08"), ("Konzept V2", "2026-01-05"), ("Zahlen", "2026-01-03")])
        self.assertEqual(bilanz.dokumente(self.v, c.LAST["projects"], "2024-01-01", "2026-01-14"), [])

    def test_whose_name_it_is(self):
        me = document_author.is_me
        self.assertTrue(me("alex beispiel", ["Alex Beispiel"]))
        self.assertTrue(me("Alex", ["Alex"]))
        for name, own in (("Alex Musterfrau", ["Alex"]), ("Alexandra Beispiel", ["Alex Beispiel"]), ("", ["Alex"]), ("Alex", [""]), ("Alex", [])):
            self.assertFalse(me(name, own), name)

    def test_an_unknown_name_is_asked_about(self):
        """Steht in Word ein anderer Name als in den Einstellungen, zeigte die Seite ohne Erklärung zu wenig."""
        E = {"Erika Musterfrau": 9, "Alex Beispiel": 2, "Max Muster": 2, "Muster, Max": 5}
        self.assertEqual(bilanz.maybe_me(E, ["Alex"]), ["Alex Beispiel", "Erika Musterfrau"])
        self.assertEqual(bilanz.maybe_me(E, ["Alex Beispiel"]), [])
        self.assertEqual(bilanz.maybe_me({}, ["Alex"]), [])
        self.office("Konzept.docx", "Alex Beispiel", "2026-01-05")
        b = bilanz.build(self.v, [], {"self_names": ["Alex"]}, self.HEUTE)
        self.assertEqual((b["docs"], b["maybe_me"]), ([], ["Alex Beispiel"]))
        b = bilanz.build(self.v, [], {"self_names": ["Alex", "Alex Beispiel"]}, self.HEUTE)
        self.assertEqual(([d["t"] for d in b["docs"]], b["maybe_me"]), (["Konzept"], []))

    def test_the_log_names_documents_of_the_app(self):
        f = self.v / c.PATHS["cockpit"] / "Briefings" / "Protokoll Routinen.md"
        f.parent.mkdir(parents=True)
        f.write_text("- 2026-01-04 10:00 · Dokument fertig: P/Alt.docx\n- 2026-01-05 10:00 · Umbenannt: P/Alt.docx → P/Neu.docx\n- 2026-01-06 10:00 · Verschoben: Q/Fremd.docx → P/Fremd.docx\n", encoding="utf-8")
        self.assertEqual(bilanz.made_here(self.v), {"P/Neu.docx": "2026-01-04"})

    def test_a_copied_note_does_not_move_a_topic(self):
        """Themen auf und ab: Das Änderungsdatum der Datei zählt nicht, „datum“ im Kopf schon."""
        N = lambda i, **k: dict({"id": "%s.md" % i, "k": "notiz", "t": str(i), "ku": "", "tags": ["beispielthema"], "kont": ["Anna Weber"], "d": "2026-01-10"}, **k)
        dated = [N(i, d="2025-06-0%d" % (i + 1), fd="2025-06-0%d" % (i + 1)) for i in range(3)]
        x = next(x for x in analyse.radar(dated + [N(i) for i in range(10, 30)], {}, self.HEUTE)["items"] if x["typ"] == "thema")
        self.assertEqual((x["n"], x["r"], x["last"], sum(x["m"]), x["with"]), (3, 0, "2025-06-03", 3, [("person:Anna Weber", 23)]))
        # Ein Eintrag mit Datum genügt, wenn weitere Notizen ohne Datum dazukommen. Sonst hieße es beim Kunden fälschlich „kein Kontakt in deinen Notizen“
        found = lambda notes: [(x["n"], x["last"]) for x in analyse.radar(notes, {}, self.HEUTE)["items"] if x["typ"] == "thema"]
        self.assertEqual((found(dated[:1] + [N(10)]), found(dated[:1]), found([N(10), N(11)])), ([(1, "2025-06-01")], [], []))
        (self.v / "Kopie.md").write_text("---\ndatum: 2025-03-02\n---\nText", encoding="utf-8")
        with mock.patch.dict(analyse._cache, {"key": None, "data": None}):
            self.assertEqual([(n["d"], n.get("fd")) for n in analyse.build(self.v, {})["notes"]], [("2025-03-02", "2025-03-02")])

    def test_eintraege_im_workplace(self):
        c.WORKPLACE = True
        (self.v / self.rel).write_text("---\ntyp: projekt\n---\n## Logbuch\n\n- Entschieden 20.12.: Pilot mit einem Fachbereich\n- Entschieden 31.12.2025: Start im Januar\n", encoding="utf-8")
        s = lambda d, p, h="x": {"projekt": p, "datum": d, "daily": "Tage/%s.md" % d, "h": h, "org": None, "personen": ["a"]}
        day = lambda d, body: ("Tage/%s.md" % d, {"typ": "daily", "datum": d, "body": body})
        c.LAST["ix"] = type("Ix", (), {
            "items": {"a": {"typ": "person", "name": "Anna Weber"}, **dict([day("2026-01-12", "## x\n\nA\n\n## x\n\nB"), day("2026-01-13", "## x\n\nOhne Bezug"), day("2026-01-20", "## x\n\nMorgen")])},
            "sections": [s("2026-01-12", self.rel), s("2026-01-12", self.rel), s("2026-01-13", None), s("2026-01-20", self.rel)],
            "tasks": [{"done": True, "raw": "- [x] A ✅ 2026-01-10", "text": "A", "projekt": self.rel, "path": self.rel}, {"done": True, "raw": "- [x] B", "text": "B", "projekt": self.rel, "path": self.rel}]})()
        notes = [{"id": self.rel, "k": "projekt", "t": "Datenplattform", "kont": []},
                 {"id": self.rel.rsplit("/", 1)[0] + "/Gespräche/2026-01-09 – Runde.md", "k": "gespraech", "t": "2026-01-09 – Runde", "fd": "2026-01-09", "kont": ["Alex Beispiel", "Anna Weber"]},
                 {"id": self.rel.rsplit("/", 1)[0] + "/Artefakte/Ohne Datum.md", "k": "notiz", "t": "Ohne Datum", "kont": []},
                 {"id": "Personen/Anna Weber.md", "k": "notiz", "t": "Anna Weber", "fd": "2026-01-09", "db": 1, "kont": []}]
        b = bilanz.build(self.v, notes, {"self_names": ["Alex Beispiel"]}, self.HEUTE)
        L = [(x[0], x[1], x[2]) for x in b["items"]]
        self.assertEqual([x for x in L if x[2] == "b"], [("2025-12-20", 0, "b"), ("2025-12-31", 0, "b")])
        self.assertEqual([(m[0], m[1], m[2]) for m in b["marks"]], [("2025-12-31", 0, "fork"), ("2025-12-20", 0, "fork")][::1 if b["marks"][0][0] > b["marks"][-1][0] else -1])
        self.assertIn(("2026-01-10", 0, "e"), L)
        self.assertEqual([x for x in L if x[2] in "tg"], [("2026-01-09", 0, "g"), ("2026-01-12", 0, "t"), ("2026-01-13", -1, "t")])   # Daily Note je Projekt einmal, Zukunft nie
        self.assertEqual(b["leute"], ["Anna Weber"])
        self.assertFalse([x for x in L if x[0] > "2026-01-14"])


class ErsterStart(unittest.TestCase):
    """Neue Nutzer ohne Notizordner: Das Beispiel muss sich auf jedem System anlegen lassen und nie Eigenes berühren."""
    def setUp(self):
        self.pfade, self.ui = dict(c.PATHS), dict(server._ui)
        self.w = Path(tempfile.mkdtemp(prefix="wp-erster-"))

    def tearDown(self):
        c.PATHS.clear()
        c.PATHS.update(self.pfade)
        server._ui.update(self.ui)

    def test_beispiel_in_beiden_sprachen(self):
        for lang, projekt in (("de", "Datenplattform"), ("en", "Data platform")):
            v = self.w / lang / "Workplace Beispiel"
            beispiel.anlegen(v, lang, dt.datetime(2026, 12, 18, 10, 25))
            self.assertTrue(beispiel.lesen(v))
            self.assertTrue((v / "System" / "calendar.ics").is_file())
            self.assertTrue(list(v.glob("Projekte/*/%s" % projekt)), "Projekt %s fehlt" % projekt)

    def test_voller_ordner_bleibt_unberuehrt(self):
        v = self.w / "Eigene Notizen"
        v.mkdir()
        (v / "Notiz.md").write_text("Eigener Text", encoding="utf-8")
        with self.assertRaises(c.Conflict):
            beispiel.anlegen(v)
        self.assertEqual([p.name for p in v.iterdir()], ["Notiz.md"])

    def test_termin_liegt_immer_in_der_zukunft(self):
        for h in range(24):
            j = dt.datetime(2027, 1, 1, h, 25)      # ein Freitag: spät am Abend zählt erst der Montag
            t = beispiel.termin_zeit(j)
            self.assertGreater(t, j)
            self.assertTrue(t.date() == j.date() or t.weekday() < 5)

    def test_ohne_vault_kommt_der_fehler_sofort(self):
        """Nach der Sprachwahl wartete die Seite 20 Sekunden auf Daten, die es ohne Notizordner nicht geben kann."""
        server._ui.update(data=None, built=0, building=False, error="Noch kein Vault eingerichtet.", want=7, have=3, fehl=7)
        t0 = dt.datetime.now()
        self.assertIsNone(server.ui_fresh(5))
        self.assertLess((dt.datetime.now() - t0).total_seconds(), 1)


class PagesAfterChange(unittest.TestCase):
    """2.23.1: Nach einem zurückgenommenen Import stand die Person noch in Kontakte, wenn gerade die Seiten neu gebaut wurden."""
    def test_change_during_a_build(self):
        before = dict(server._ui)
        self.addCleanup(lambda: (server._ui.clear(), server._ui.update(before)))
        data, started, go = ["old"], threading.Event(), threading.Event()

        def build():
            seen = data[0]
            started.set()
            go.wait(5)
            return {"seen": seen}
        with mock.patch.multiple(server, build_ui=build, ampel=lambda: {}):
            server._ui.update(data=None, built=0, building=False, error=None, want=0, have=0, dirty=False)
            server.ui_get(wait=False)
            self.assertTrue(started.wait(5))
            data[0] = "new"             # the running build has already read the old state
            threading.Timer(0.3, go.set).start()
            self.assertEqual(server.ui_get(force=True)["seen"], "new")
            for _ in range(50):
                if not server._ui["building"]:
                    break
                threading.Event().wait(0.1)
            self.assertFalse(server._ui["building"])


class Handbuch(unittest.TestCase):
    """Das Handbuch ist vollständig: Wer eine Einstellung oder Seite baut, erklärt sie auch dort."""
    @classmethod
    def setUpClass(cls):
        cls.app = (Path(c.__file__).resolve().parent / "web" / "cockpit.html").read_text(encoding="utf-8")
        a = cls.app.index("const HB = [")
        js = cls.app[a + 11:cls.app.index("];", cls.app.index('{id: "tasten"', a)) + 1]
        cls.hb = json.loads(re.sub(r"([{,]\s*)(id|t|i|img|w|s|v|st|g|tag|gr|md|mn):\s", r'\1"\2": ', js))
        cls.grp = json.loads(re.search(r"const HB_GRP = (\[.*?\]);\n", cls.app, re.S).group(1))

    def test_jede_einstellung_ist_erklaert(self):
        text = " ".join(x for h in self.hb if h.get("st") or h["id"] == "einstellungen" for x in h["s"])
        fehlt = [t for t in sorted(set(re.findall(r'\bfr\("([^"]+)"', self.app))) if t.split(": ")[0] not in text]
        self.assertEqual(fehlt, [], "Einstellung ohne Erklärung im Handbuch")

    def test_jeder_bereich_hat_ein_kapitel(self):
        reiter = re.findall(r'"(\w+)"', " ".join(re.findall(r"\[([^\[\]]*)\]", re.search(r"const ST_GROUPS = (.*?);\n", self.app, re.S).group(1))))
        self.assertGreater(len(reiter), 15)
        self.assertEqual([r for r in reiter if r not in {h.get("st") for h in self.hb}], [])

    def test_jedes_kapitel_steht_genau_einmal_in_der_liste(self):
        self.assertEqual(sorted(i for _, _, ids in self.grp for i in ids), sorted(h["id"] for h in self.hb))

    def test_jedes_bild_ist_da(self):
        bilder = {h.get("img") for h in self.hb} | {g[3] for h in self.hb for g in h.get("g") or []}
        ordner = Path(c.__file__).resolve().parent / "web" / "handbuch"
        self.assertEqual([b for b in sorted(filter(None, bilder)) if not (ordner / (b + ".jpg")).exists()], [])

    def test_jeder_text_hat_eine_englische_fassung(self):
        en = (Path(c.__file__).resolve().parent / "web" / "i18n" / "en.js").read_text(encoding="utf-8")
        T = [x for h in self.hb for x in [h["t"], h["w"], h.get("v")] + h["s"] + [y for z in h.get("tag") or [] for y in z[1:]]
             + [y for t, _, w, _, L in h.get("g") or [] for y in [t, w] + sum(L, [])] if x]
        self.assertEqual([x for x in T if json.dumps(x, ensure_ascii=False) + ":" not in en], [])


class Review216(unittest.TestCase):
    """Funde der Gesamtprüfung vor 2.1.6."""
    @classmethod
    def setUpClass(cls):
        w = Path(c.__file__).resolve().parent
        cls.app = (w / "web" / "cockpit.html").read_text(encoding="utf-8")
        cls.wurzel = w
        en = (w / "web" / "i18n" / "en.js").read_text(encoding="utf-8")
        a = "window.I18N.en = "
        cls.en = json.loads(en[en.index(a) + len(a):].rstrip().rstrip(";"))

    def test_server_messages_have_english_text(self):
        q = (self.wurzel / "server.py").read_text(encoding="utf-8")
        T = set(re.findall(r'(?:Conflict|ValueError)\("([^"%]{12,}[.?!])"\)', q))
        self.assertGreater(len(T), 40)
        rx = [re.compile("^(?:%s)$" % re.sub(r"\(\?<([a-z]+)>", r"(?P<\1>", p)) for p, _ in self.en["rx"]]
        num = lambda t: re.sub(r"\d+", "#", t)
        fehlt = [t for t in sorted(T) if t not in self.en["full"] and num(t) not in self.en["num"] and not any(r.match(t) for r in rx)]
        self.assertEqual(fehlt, [])

    def test_libreoffice_converts_one_at_a_time(self):
        import office
        import threading
        import time
        import types
        jetzt, hoechst = [0], [0]

        def run(cmd, **kw):
            jetzt[0] += 1
            hoechst[0] = max(hoechst[0], jetzt[0])
            time.sleep(.05)
            aus = Path(cmd[cmd.index("--outdir") + 1]) / (Path(cmd[-1]).stem + ".pdf")
            aus.write_bytes(b"%PDF-1.4")
            jetzt[0] -= 1
        alt = office.subprocess, office.soffice, office.cache_dir
        with tempfile.TemporaryDirectory() as t:
            office.subprocess, office.soffice, office.cache_dir = types.SimpleNamespace(run=run), lambda: "soffice", lambda: Path(t)
            try:
                T = [threading.Thread(target=office._soffice_pdf, args=(Path(t) / ("d%d.docx" % i), Path(t) / ("d%d.pdf" % i))) for i in range(4)]
                [x.start() for x in T]
                [x.join() for x in T]
                self.assertEqual((hoechst[0], sum((Path(t) / ("d%d.pdf" % i)).exists() for i in range(4))), (1, 4))
            finally:
                office.subprocess, office.soffice, office.cache_dir = alt

    def test_download_name_is_consistent(self):
        yml = (self.wurzel / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        name = re.search(r'latest/download/([\w.-]+)"', (self.wurzel / "website" / "bauen.py").read_text(encoding="utf-8")).group(1)
        self.assertIn("/tmp/" + name, yml)
        self.assertIn("--prefix=%s/" % name[:-4], yml)
        self.assertIn("<code>%s</code>" % name, (self.wurzel / "website" / "installation.py").read_text(encoding="utf-8"))

    def test_preparation_ticked_off_by_hand(self):
        today, st = dt.date(2027, 1, 4), {"focus": {"2027-01-03": "Alter Satz"}, "focus_off": {"meet|alt": {"mark": "done", "date": "2026-10-01"}}}
        neu.focus_mark(st, "meet|b", "done", today)
        self.assertEqual(sorted(st["focus_off"]), ["meet|b"])      # zu alte Einträge sind weg
        self.assertEqual(st["focus"], {"2027-01-03": "Alter Satz"})      # früher Gespeichertes bleibt liegen
        plan = neu.focus_done_prep([{"key": "a", "status": "fehlt", "suggest": [1]}, {"key": "b", "status": "fehlt", "suggest": [1]}], st)
        self.assertEqual([(p["status"], p["suggest"]) for p in plan], [("fehlt", [1]), ("ok", [])])
        neu.focus_mark(st, "meet|b", "", today)
        self.assertEqual(st["focus_off"], {})

    def test_smallest_font_is_12_pixels(self):
        # 7px: die verkleinerte Seite im Muster der Schriftwahl, kein Text zum Lesen
        self.assertEqual(sorted(set(re.findall(r"font-size:(?:[0-9]|1[01])(?:\.\d+)?px", self.app)) - {"font-size:7px"}), [])



class AccessKeyExpiry(unittest.TestCase):
    """Dauerhafter KI-Schlüssel (2.1.7): gilt ein Jahr, Hinweis 14 Tage vorher."""
    def setUp(self):
        import datetime as dt
        self.dt, self.state = dt, {}
        self.tmp = tempfile.TemporaryDirectory()
        self.old = server.state_get, server.state_update, server.KI_TOKEN_FILE, dict(c.CLAUDE_ENV), server.claude_check
        server.state_get, server.state_update = lambda: self.state, lambda f: f(self.state)
        server.KI_TOKEN_FILE, server.claude_check = Path(self.tmp.name) / "ki-zugang.txt", lambda *a: None

    def tearDown(self):
        server.state_get, server.state_update, server.KI_TOKEN_FILE, env, server.claude_check = self.old
        c.CLAUDE_ENV.clear()
        c.CLAUDE_ENV.update(env)
        self.tmp.cleanup()

    def day(self, ago):
        return (self.dt.date.today() - self.dt.timedelta(days=ago)).isoformat()

    def test_new_key_is_silent_and_old_login_date_does_not_count(self):
        self.state["auth_ends"] = self.day(-3)
        self.assertEqual(server.auth_info()["key"], False)
        server.claude_token_save("sk-ant-" + "a" * 30)
        self.assertEqual((self.state.get("auth_ends"), self.state["key_saved"], server.key_ends(), server.auth_info()), (None, self.day(0), self.day(-365), None))

    def test_warning_starts_14_days_before(self):
        server.claude_token_save("sk-ant-" + "a" * 30)
        for ago, days in ((350, None), (351, 14), (365, 0), (366, -1)):
            self.state["key_saved"] = self.day(ago)
            self.assertEqual((server.auth_info() or {}).get("days"), days, ago)

    def test_key_from_older_version_uses_file_date(self):
        import os
        import time
        server.claude_token_save("sk-ant-" + "a" * 30)
        self.state.clear()
        t = time.time() - 360 * 86400
        os.utime(server.KI_TOKEN_FILE, (t, t))
        self.assertIn(server.auth_info()["days"], (4, 5, 6))
        server.ki_token_remove()
        self.assertEqual((server.key_ends(), server.auth_info()), ("", None))


class Landmarks(Basis):
    """Moments of the time travel: clear wording counts, plans and questions do not."""

    def src(self, text, rel="Tage/2026/2026-12/2026-12-10.md", day="2026-12-10", projects=()):
        return landmarks.Source(rel, "", text, day, list(projects), [])

    def collect(self, text, known=None, **k):
        return landmarks.collect([self.src(text, **k)], known or {}, "2026-01-01", "2026-12-20")

    def test_every_kind_has_wording_and_a_picture_text(self):
        js = (Path(landmarks.__file__).parent / "web" / "landmarks.js").read_text(encoding="utf-8")
        for k in landmarks.KINDS:
            self.assertRegex(js, r"(?m)^ %s: \[" % k)
        self.assertEqual((len(landmarks.KINDS), set(landmarks._CLEAR_EN)), (24, set(landmarks.KINDS)))

    def test_clear_wording(self):
        for kind, text in (("fork", "Wir haben uns für den Pilot entschieden."), ("bottle", "Angebot an die Stadt Musterstadt abgeschickt."), ("foundation", "Auftrag vom Landkreis Beispiel erhalten."),
                           ("rockfall", "Kein Zuschlag für das zweite Los."), ("wheel", "Go-live im ersten Fachbereich."), ("lantern", "Erkenntnis: Weniger Folien, mehr Gespräch."),
                           ("campfire", "Workshop held with 9 people."), ("foundation", "Order received from Alex Beispiel.")):
            self.assertIn(kind, landmarks.judge(text)[0], text)

    def test_plans_negations_and_questions_are_only_candidates(self):
        for text in ("Angebot soll morgen abgeschickt werden.", "Wurde das Konzept fertiggestellt?", "Der Auftrag wurde nicht erteilt.", "The offer should be sent tomorrow."):
            self.assertEqual(landmarks.judge(text)[0], [], text)

    def test_tasks_and_records_stay_out(self):
        marks, todo = self.collect("- [x] Angebot abgeschickt\n\n## Transkript\n\nAngebot wurde abgeschickt, sagt Alex Beispiel.\n")[:2]
        self.assertEqual((marks, todo), ([], []))

    def test_verdict_of_the_ai_and_of_the_user(self):
        text = "Der Vorstand entscheidet sich nächste Woche."
        marks, todo = self.collect(text)[:2]
        self.assertEqual((marks, [r["line"] for r in todo]), ([], [text]))
        key = todo[0]["key"]
        row = {"kind": "fork", "title": "A statt B", "weight": 3, "checked": "2026-12-11T08:00", "mark": ""}
        marks, todo = self.collect(text, {key: row})[:2]
        self.assertEqual(([(m[2], m[3], m[6], m[7]) for m in marks], todo), ([("fork", "A statt B", 3, 0)], []))
        self.assertEqual(self.collect(text, {key: dict(row, mark="shaped")})[0][0][7], 1)
        self.assertEqual([m[7:10:2] for m in self.collect(text, {key: dict(row, mark="low")})[0]][0], [1, "low"])
        self.assertEqual(self.collect(text, {key: dict(row, mark="hidden")})[0], [])

    def test_the_ai_cannot_remove_what_the_user_said(self):
        no = {"kind": "", "title": "", "weight": 0, "checked": "2026-12-11T08:00", "mark": ""}
        text = "- Entschieden 09.12.2026: Pilot mit einem Fachbereich"
        key = landmarks.key_of("Pilot mit einem Fachbereich")
        self.assertEqual([(m[0], m[2], m[6]) for m in self.collect(text, {key: no})[0]], [("2026-12-09", "fork", 1)])
        text = "Go-live im ersten Fachbereich."
        key = landmarks.key_of(text)
        self.assertEqual(self.collect(text, {key: no})[0], [])
        self.assertEqual([m[2] for m in self.collect(text, {key: dict(no, mark="shaped")})[0]], ["wheel"])

    def test_answer_of_the_ai(self):
        rows = [{"key": "a" * 14}, {"key": "b" * 14}]
        self.assertIsNone(landmarks.parse("Das kann ich nicht.", rows))
        r = landmarks.parse('```json\n[{"nr": 2, "muster": "gate", "titel": " Der Landkreis Beispiel gibt das Portal frei ", "gewicht": 9}, {"nr": 7, "muster": "gate"}, {"nr": 1, "muster": "unbekannt"}]\n```', rows)
        self.assertEqual([(x["kind"], x["title"], x["weight"]) for x in r], [("", "", 0), ("gate", "Der Landkreis Beispiel gibt das Portal frei", 3)])
        self.assertEqual(len(landmarks.parse("[]", rows)), 2)

    def test_an_unclear_title_of_the_ai_is_not_shown(self):
        """Since 2.37.0: the AI checks its own title, and a last rule sorts out what nobody understands."""
        good = "Der Landkreis Beispiel gibt das Budget für das neue Portal frei"
        ask = lambda title, more="": landmarks.parse('[{"nr": 1, "muster": "gate", "titel": "%s", "gewicht": 2%s}]' % (title, more), [{"key": "a" * 14}])[0]["title"]
        self.assertEqual((ask(good), ask(good, ', "klar": true'), ask(good, ', "klar": false')), (good, good, ""))
        for bad in ("Ja", "Freigabe da", "4711 123456 XY AB", "Konzept_neu_v2 liegt beim Landkreis Beispiel", "Angebot.docx an den Landkreis Beispiel geschickt"):
            self.assertEqual(ask(bad), "", bad)

    def test_titles_from_older_rules_are_read_once_more(self):
        text = "Der Vorstand entscheidet sich nächste Woche."
        key, row = landmarks.key_of(text), {"kind": "fork", "title": "A statt B", "weight": 3, "checked": "2026-12-11T08:00", "mark": ""}
        old = landmarks.RECHECK_BEFORE
        try:
            landmarks.RECHECK_BEFORE = "2026-12-12T00:00"
            marks, todo = self.collect("Wurde das Konzept fertiggestellt?\n\n" + text, {key: row})[:2]
            self.assertEqual(([m[3] for m in marks], [r["again"] for r in todo], todo[-1]["key"]), (["A statt B"], [0, 1], key))      # stays on display, new lines come first
            self.assertEqual(self.collect(text, {key: dict(row, checked="2026-12-12T08:00")})[1], [])
            self.assertEqual(self.collect(text, {key: dict(row, kind="")})[1], [])
        finally:
            landmarks.RECHECK_BEFORE = old

    def test_a_cryptic_file_shows_its_heading(self):
        import bilanz
        import docx
        import document_peek
        for name, want in (("4711_123456_XYZ_AB_CD", True), ("Scan0012", True), ("IMG_20260304", True), ("AGB 2026", False), ("Vita", False), ("Konzept Beteiligung 2026-11-02", False), ("2026-11-02_Angebot_Musterstadt_v3", False)):
            self.assertEqual(document_peek.cryptic(name), want, name)
        d = docx.Document()
        d.add_heading("Rahmenvertrag Beratung", 0)
        d.add_paragraph("Der Landkreis Beispiel und Alex Beispiel vereinbaren eine Beratung über zwei Jahre mit festen Tagen.")
        (self.v / "Projekte" / "Ablage").mkdir(parents=True, exist_ok=True)
        f = self.v / "Projekte" / "Ablage" / "4711_123456_XYZ_AB_CD.docx"
        d.save(str(f))
        broken = f.with_name("9999_888777_AB.pdf")
        broken.write_bytes(b"no pdf")
        before = f.read_bytes()
        r = document_peek.peek(f)
        self.assertEqual((r["title"], r["lead"].startswith("Der Landkreis Beispiel und")), ("Rahmenvertrag Beratung", True))
        self.assertEqual(document_peek.peek(broken), {"title": "", "lead": "", "pages": 0})
        L = bilanz.shown_names(self.v, [{"t": x.stem, "r": x.relative_to(self.v).as_posix()} for x in (f, broken)] + [{"t": "Konzept Beteiligung 2026-11-02 v2", "r": "Projekte/K.docx"}])
        self.assertEqual([x["n"] for x in L], ["Rahmenvertrag Beratung", "", "Konzept Beteiligung"])
        self.assertEqual((f.read_bytes(), f.exists()), (before, True))
        self.assertEqual(server.landmark_document(self.v, {"rel": f.relative_to(self.v).as_posix()})["title"], "Rahmenvertrag Beratung")
        for rel in ("", "../x.pdf", "Projekte/fehlt.pdf", "Projekte"):
            self.assertRaises(c.Conflict, server.landmark_document, self.v, {"rel": rel})

    def test_titles_make_sense_on_their_own(self):
        """Since 2.1.15: no file names, no fragments, no text that needs its neighbours."""
        h = landmarks.headline("[Fakten] Alles ruhig. Auftrag der Stadt Musterstadt erhalten. Danach Kaffee.", "foundation")
        self.assertEqual(h, "Auftrag der Stadt Musterstadt erhalten")
        long = landmarks.headline("Angebot an den Landkreis Beispiel abgeschickt, " + "dazu viele weitere Einzelheiten, " * 8, "bottle")
        self.assertLessEqual(len(long), landmarks.MAX_TITLE + 2)
        self.assertTrue(long.startswith("Angebot an den Landkreis Beispiel abgeschickt"))
        for text, want in (("Pilot mit drei Fachbereichen beschlossen", True), ("Entschieden:", False), ("D", False)):
            self.assertEqual(landmarks.understandable(text), want, text)

    def test_every_moment_says_why_it_is_here(self):
        text = "Angebot an die Stadt Musterstadt abgeschickt."
        m = self.collect(text)[0][0]
        self.assertEqual((len(m), m[10], m[13]), (14, text, 1))
        self.assertIn(m[12].lower(), text.lower())
        self.assertTrue(m[12])
        row = {"kind": "bottle", "title": "Angebot liegt bei der Stadt", "weight": 2, "checked": "2026-12-11T08:00", "mark": "", "reason": "Damit begann die Zusammenarbeit."}
        m = self.collect(text, {landmarks.key_of(text): row})[0][0]
        self.assertEqual((m[3], m[11]), (row["title"], row["reason"]))

    def test_the_reason_is_stored(self):
        with K.Kern(self.v, create=True):
            pass
        key = "0123456789abcd"
        landmarks.store(self.v, [{"key": key, "kind": "fork", "title": "T", "weight": 2, "reason": "Weil"}])
        self.assertEqual(landmarks.stored(self.v)[key]["reason"], "Weil")

    def test_documents_count_once_and_need_a_name(self):
        doc = lambda t, d, x="docx", p=0: {"t": t, "d": d, "x": x, "p": p, "r": "P/%s.%s" % (t, x)}
        D = [doc("Digitalstrategie Musterstadt 2026-10-01 v1", "2026-10-01"), doc("Digitalstrategie Musterstadt 2026-11-01 v2", "2026-11-01"), doc("4711 Query (1)", "2026-11-02")]
        r = landmarks.papers(D, lambda p: "")
        self.assertEqual([(x[0], x[2], x[3]) for x in r], [("2026-11-01", "house", "Digitalstrategie Musterstadt")])
        self.assertEqual((landmarks.paper_name("Teil II"), landmarks.paper_name("Konzept_Beteiligung_final")), ("Teil II", "Konzept Beteiligung"))

    def test_goals_come_from_the_project_note(self):
        import bilanz
        self.assertIsNone(bilanz.goals_of("## Notizen\n\nNur Text."))
        g = bilanz.goals_of("## Ziele\n\n- [x] Leitbild beschlossen\n- Pilot in drei Ämtern\n\n## Sonstiges\n\n- Kein Ziel hier\n")
        self.assertEqual([(x["t"], x["done"]) for x in g["goals"]], [("Leitbild beschlossen", True), ("Pilot in drei Ämtern", False)])
        self.assertEqual(len(bilanz.goals_of("## Ziel\n\n" + "- Ein weiteres Ziel\n" * 9)["goals"]), 5)

    def test_marks_survive_a_new_verdict(self):
        with K.Kern(self.v, create=True):
            pass
        key = "0123456789abcd"
        landmarks.mark(self.v, key, "shaped")
        landmarks.store(self.v, [{"key": key, "kind": "fork", "title": "T", "weight": 2}])
        landmarks.path_store(self.v, key, "Text")
        self.assertEqual((landmarks.stored(self.v)[key]["mark"], landmarks.stored(self.v)[key]["kind"], landmarks.path_get(self.v, key)), ("shaped", "fork", "Text"))
        for own in landmarks.OWN:
            landmarks.mark(self.v, key, own)
            self.assertEqual(landmarks.stored(self.v)[key]["mark"], own)
        for wrong in (("x", "shaped"), (key, "beliebig")):
            self.assertRaises(c.Conflict, landmarks.mark, self.v, *wrong)

    def test_holidays(self):
        day = lambda n, t: self.src(t, "Tage/2026/2026-07/2026-07-%02d.md" % n, "2026-07-%02d" % n)
        S = [day(16, "## Urlaub"), day(17, "Urlaub"), day(20, "- Urlaub"), day(24, "Urlaubsplanung mit Alex Beispiel"), day(28, "Urlaub Erika")]
        self.assertEqual(landmarks.away(self.v, S, ["Alex Beispiel"], ["Erika Musterfrau"], "2026-01-01", "2026-12-20"), [["2026-07-16", "2026-07-20"]])


class FirstSetup(unittest.TestCase):
    """Aussehen beim ersten Start, Vorschlag für den Notizordner, verwechselte Kalender-Links."""

    def look_after_start(self, text):
        old = c.CONFIG_PATH
        with tempfile.TemporaryDirectory() as d:
            c.CONFIG_PATH = Path(d) / "config.json"
            try:
                if text is not None:
                    c.CONFIG_PATH.write_text(text, encoding="utf-8-sig")
                server.move_theme()
                server.move_theme()
                raw = c.CONFIG_PATH.read_text(encoding="utf-8-sig") if c.CONFIG_PATH.exists() else None
                try:
                    return raw and json.loads(raw).get("app")
                except ValueError:
                    return raw
            finally:
                c.CONFIG_PATH = old

    def test_design_sets_leave_the_settings(self):
        """Die Design-Sets sind abgelöst: Ihre Einträge verschwinden, alles andere bleibt, eine dunkle Fläche bleibt dunkel."""
        for text, want in ((None, None), ('{"vault_path": "/tmp/x"}', None), ('{"app": {"lang": "en", "theme": "natur", "theme_farben": {}}}', {"lang": "en"}),
                           ('{"app": {"theme": "klassisch", "theme_dark": true}}', {"glass_mode": "dark"}), ('{"app": {"theme": "weltraum"}}', {"glass_mode": "dark"}),
                           ('{"app": {"theme": "pixel", "theme_dark": true, "glass_mode": "light"}}', {"glass_mode": "light"}), ("{kaputt", "{kaputt")):
            self.assertEqual(self.look_after_start(text), want, text)

    def test_own_background(self):
        """Nur JPEG, nichts Fremdes. Ein ersetztes Bild liegt danach im Sicherungsordner."""
        import base64
        jpg = lambda x: "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + x).decode()
        for bad in ("", "data:image/png;base64,iVBORw0K", "kein Bild", "<svg/>"):
            self.assertRaises(ValueError, appearance.picture_bytes, bad)
        self.assertEqual(appearance.picture_bytes(jpg(b"eins")), b"\xff\xd8\xffeins")
        self.assertEqual(set(appearance.KEYS) - set(server.APP_DEFAULTS), set())
        for k, (allowed, _) in appearance.CHOICES.items():
            self.assertIn(server.APP_DEFAULTS[k], allowed)

    def test_calendar_links(self):
        n = einrichtung.calendar_link
        o = "https://outlook.office365.com/owa/calendar/abc@example.org/def/calendar"
        self.assertEqual(n(" <%s.html> " % o), o + ".ics")
        self.assertEqual(n("https://cloud.example.org/index.php/apps/calendar/p/AbC123/dayGridMonth/now"), "https://cloud.example.org/remote.php/dav/public-calendars/AbC123?export")
        for same in (o + ".ics", "https://example.org/calendar.html", "web" + "cal://example.org/a.ics", "https://calendar.google.com/calendar/ical/x/private-y/basic.ics"):
            self.assertEqual(n(same), same)
        with self.assertRaises(c.Conflict):
            einrichtung.caltest("https://calendar.google.com/calendar/embed?src=x")

    def test_install_scripts_have_no_curly_quotes(self):
        """PowerShell liest „ “ ” wie gerade Anführungszeichen, der Text bricht dann mitten im Satz ab."""
        root = Path(c.__file__).resolve().parent
        for f in root.glob("*.ps1"):
            bad = [i for i, l in enumerate(f.read_text(encoding="utf-8-sig").splitlines(), 1) if re.search("[„“”‚‘’]", l.split("#")[0] if l.lstrip().startswith("#") else l)]
            self.assertEqual(bad, [], f.name)

    def test_suggested_folder_is_not_created(self):
        self.assertTrue(einrichtung.suggest_folder().endswith("Meine Notizen"))
        self.assertTrue(einrichtung.suggest_folder("en").endswith("My Notes"))



class TopicsAndRegions(unittest.TestCase):
    """2.1.12: Arbeitsfelder, Umkreis und Bundesländer für alle Berufe."""
    def region(self, *terms):
        return topics.Region([{"name": t, "terms": [t]} for t in terms], c.term_rx)

    def test_radius_and_states(self):
        r = self.region("PLZ 30159 + 50 km")
        for text, want in (("Neue Kita in Hannover", True), ("Unfall bei Lehrte", True), ("Kita in Celle eröffnet", True), ("München baut", False), ("Der Rat tagt", False)):
            self.assertEqual(bool(r.search(text)), want, text)
        self.assertEqual(r.largest(1), ["Hannover"])
        self.assertTrue(self.region("Bundesland Hessen").search("Neues Freibad in Kassel"))
        self.assertFalse(self.region("Bundesland Hessen").search("Neues Freibad in Hannover"))
        self.assertTrue(self.region("Harz").search("Schnee im Harz"))

    def test_ambiguous_place_names_need_context(self):
        r = self.region("PLZ 45127 + 10 km")
        self.assertFalse(r.search("Kinder und gesundes Essen"))
        self.assertTrue(r.search("Neue Schule in Essen"))

    def test_both_words_must_appear(self):
        rx = c.term_rx("Schule + Inklusion")
        self.assertTrue(rx.search("Inklusion an der Schule"))
        self.assertFalse(rx.search("Die Schule beginnt"))

    def test_news_search_only_on_request(self):
        field = topics.catalog()["fields"][0]
        T = {"themen": [{"name": topics.topic_key(field["name"], t["name"]), "terms": t["terms"]} for t in field["topics"]], "suche": []}
        r = self.region("PLZ 30159 + 50 km")
        self.assertEqual(list(topics.search_sources(T, r)), [])
        T["suche"] = [{"name": field["name"], "terms": ["Region"]}]
        found = topics.search_sources(T, r)
        self.assertTrue(found and all("news.google.com" in s["url"] and "Hannover" in s["url"] for s in found))

    def test_catalogue_is_complete(self):
        cat = topics.catalog()
        names = [f["name"] for f in cat["fields"]]
        self.assertEqual(len(names), len(set(names)))
        for f in cat["fields"]:
            re.compile(f["jobs"])
            self.assertTrue(0 <= f["group"] < len(cat["groups"]) and len(f["topics"]) >= 3 and f["sources"], f["name"])
            for s in f["sources"]:
                self.assertRegex(s["url"], r"^https://")
        self.assertEqual([n for h in cat["hide"] for n in h["fields"] if n not in names], [])
        self.assertEqual([n for n in ("Hannover", "Kassel", "Passau") if not any(t[0] == n for t in topics.places()["towns"])], [])
        en = Review216.en if hasattr(Review216, "en") else None
        if en is None:
            Review216.setUpClass()
            en = Review216.en
        labels = cat["groups"] + names + [t["name"] for f in cat["fields"] for t in f["topics"]] + [h["name"] for h in cat["hide"]] + [s["kind"] for f in cat["fields"] for s in f["sources"]]
        self.assertEqual(sorted({x for x in labels if x not in en["full"]}), [])

    def test_existing_users_keep_their_reader_roles(self):
        old = c.CONFIG_PATH
        with tempfile.TemporaryDirectory() as d:
            try:
                for text, want in (('{"vault_path": "/tmp/x"}', "Politik und Rat"), ('{"vault_path": ""}', None), ('{"vault_path": "/tmp/x", "app": {"leser": [{"name": "Eigene", "blick": "x"}]}}', "Eigene")):
                    c.CONFIG_PATH = Path(d) / "config.json"
                    c.CONFIG_PATH.write_text(text, encoding="utf-8")
                    server.keep_reader_roles()
                    server.keep_reader_roles()
                    roles = json.loads(c.CONFIG_PATH.read_text(encoding="utf-8-sig"))["app"]["leser"]
                    self.assertEqual(roles[0]["name"] if roles else None, want)
            finally:
                c.CONFIG_PATH = old

    def test_saving_a_selection_keeps_everything_else(self):
        root = Path(c.__file__).resolve().parent
        with tempfile.TemporaryDirectory() as d:
            v = Path(d)
            f = v / quellen._rel_news()
            f.parent.mkdir(parents=True, exist_ok=True)
            text = (root / "vorlagen" / "Vault" / "00 Cockpit" / "Quellen.md").read_text(encoding="utf-8")
            text = text.replace("### Region\n", "### Region\n- **Bergland:** Bergland, Obertal\n", 1).rstrip() + "\n\n## Eigene Notizen\n\nBleibt stehen.\n"
            f.write_text(text, encoding="utf-8")
            quellen.terms_save(v, {}, {"themen": [{"name": "Werkstatt", "terms": ["Rückruf"]}]})
            new = f.read_text(encoding="utf-8")
            for x in ("- **Bergland:** Bergland, Obertal", "- **Werkstatt:** Rückruf", "Bleibt stehen."):
                self.assertIn(x, new)


class SharedFolder(unittest.TestCase):
    """The folder for terms, evidence and templates is found again and never lies outside the vault."""

    def test_place(self):
        for projects, others, want in (("Projekte", (), "Controlling"), ("03 Projekte", ("04 Personen", "05 Ressourcen"), "06 Controlling"),
                                       ("03 Projekte", ("05 Ressourcen",), "04 Controlling"), ("03 Projekte", ("04 Personen", "09 Controlling"), "09 Controlling")):
            with tempfile.TemporaryDirectory() as t, mock.patch.dict(c.PATHS, projects=projects):
                for n in (projects,) + others:
                    (Path(t) / n).mkdir()
                self.assertEqual(vorlagen.shared_dir(Path(t), {}), want)
                self.assertFalse((Path(t) / want).exists() and want not in others)
                (Path(t) / want).mkdir(exist_ok=True)
                self.assertEqual(vorlagen.shared_dir(Path(t), {}), want)
                self.assertEqual(vorlagen.shared_dir(Path(t), {"app": {"controlling": {"folder": "\\Büro\\Unterlagen\\"}}}), "Büro/Unterlagen")

    def test_only_in_the_vault(self):
        for v in ("../weg", "C:/Unterlagen", "a/../../b"):
            with self.assertRaises(ValueError):
                controlling.clean({"folder": v})


class ProjectLog(unittest.TestCase):
    """The log of a project reads its entries and the change log and stores nothing of its own (project_log.py)."""

    def setUp(self):
        import kern
        import project_log
        import project_plan
        self.L, self.P, self.dir = project_log, project_plan, tempfile.TemporaryDirectory()
        self.k = k = kern.Kern(Path(self.dir.name), create=True)
        k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
        k.save("projekt", {"name": "Datenplattform", "kunde": "Stadt Musterstadt", "phase": "Gespräch"})
        k.save("projekt", {"name": "Leitbild", "kunde": "Stadt Musterstadt"})
        self.pid = self.P.project_id(k, "Datenplattform")

    def tearDown(self):
        self.k.db.close()
        self.dir.cleanup()

    def texts(self, project="Datenplattform"):
        return [x["text"] for x in self.L.rows(self.k, project)]

    def test_changes_show_old_and_new_words(self):
        rid = self.P.save(self.k, "Datenplattform", "milestone", {"name": "Aufbau", "due_on": "2026-05-04"})
        self.P.save(self.k, "Datenplattform", "milestone", {"due_on": "2026-06-01"}, rid)
        x = self.L.rows(self.k, "Datenplattform")[0]
        self.assertEqual((x["kind"], [c[1:3] for c in x["changes"]]), ("auto", [["04.05.2026", "01.06.2026"]]))

    def test_every_field_has_a_name_and_every_choice_a_word(self):
        L, P = self.L, self.P
        self.assertEqual([(t, f) for t, F in P.TABLES.items() for f in F if f not in L.SKIP and not ((t, f) in L.OWN or f in L.FIELDS or f in P.FIELD_LABELS)], [])
        raw = [(t, f, x) for t, F in P.TABLES.items() for f, kind in F.items() if kind.startswith("choice:") and t != "evidence" for x in kind[7:].split("|") if x and L._show(self.k, t, f, x) == (x, False)]
        self.assertEqual(raw, [])           # evidence belongs to the own company, its changes stand in no project

    def test_line_says_what_changed(self):
        k, P, D = self.k, self.P, "Datenplattform"
        k.save("person", {"name": "Erika Musterfrau"})
        last = lambda: self.L.rows(k, D)[0]
        P.save(k, D, "team_member", {"person_id": "Erika Musterfrau"})
        self.assertEqual(last()["text"], "Neu im Team: Erika Musterfrau")
        P.save(k, D, "team_member", {"person_id": "Erika Musterfrau", "level": "lead"})
        self.assertEqual((last()["text"], last()["changes"][0][:3]), ("Team geändert: Erika Musterfrau", ["Ebene", "", "Leitung"]))
        a, b = P.save(k, D, "work_package", {"name": "Katalog"}), P.save(k, D, "work_package", {"name": "Schulung"})
        P.save(k, D, "work_package", {"after": [a]}, b)
        self.assertEqual(last()["changes"][0][:3], ["Beginnt nach", "", "Katalog"])
        P.save(k, D, "project_plan", {"day_rate_cents": 123456700})
        self.assertEqual([c[:3] for c in last()["changes"]], [["Satz", "", "1.234.567,00 €"]])
        P.save(k, D, "work_package", {"planned_days": 1234567.5}, a)
        self.assertEqual(last()["changes"][0][2], "1234567,5")
        s, n = P.save(k, D, "strand", {"name": "Technik"}), len(self.texts())
        P.save(k, D, "work_package", {"strand_id": s}, a)
        P.save(k, D, "work_package", {"strand_id": s}, b)
        P.remove(k, D, "strand", s)
        self.assertEqual((len(self.texts()), last()["text"], {c[4] for c in last()["changes"]}), (n + 3, "Strang gelöscht: Technik", {"Katalog", "Schulung"}))

    def test_state_and_goal_of_the_note(self):
        k, P = self.k, self.P
        P.set_state(k, self.pid, "Der Pilot läuft.")
        P.set_state(k, self.pid, "Der Pilot ist fertig.")
        P.note_log(k, self.pid, "Ziel des Projekts", "Alt", "Neu")
        P.note_log(k, self.pid, "Ziel des Projekts", "Neu", " Neu ")
        self.assertEqual(sorted(t for t in self.texts() if not t.startswith("Projekt ")), ["Stand festgehalten", "Stand geändert", "Ziel des Projekts geändert"])
        self.assertIsNone(P.last_change(k, self.pid))                   # the note is not taken back from here

    def test_own_entries_stand_once(self):
        self.P.save(self.k, "Datenplattform", "log_entry", {"kind": "decision", "text": "Wir beginnen mit dem Einkauf."})
        self.assertEqual([t for t in self.texts() if "Einkauf" in t], ["Wir beginnen mit dem Einkauf."])
        self.assertEqual([t for t in self.texts("Leitbild") if "Einkauf" in t], [])

    def test_undo_leaves_a_task_one_strand(self):
        """A task went into a package meanwhile: undoing an older change of its strand does not give it a second one."""
        n = "A-%d" % server.tasks.number(server.tasks.save(self.k, {"text": "Liste schicken", "projekt_id": self.pid}))
        strand, package = (self.P.save(self.k, self.pid, t, {"name": "Betrieb"}) for t in ("strand", "work_package"))
        self.P.set_task(self.k, self.pid, n, strand)
        self.P.set_task(self.k, self.pid, n, "")
        nr = self.k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]
        self.P.link_task(self.k, self.pid, n, package)
        self.k.undo(nr)
        self.assertEqual(tuple(self.k.db.execute("SELECT strand_id, package_id FROM aufgabe").fetchone()), (None, package))

    def test_undone_changes_leave_the_overview(self):
        self.P.save(self.k, "Datenplattform", "goal", {"text": "Weniger Papier"})
        x = self.L.latest(self.k, "Datenplattform")[0]
        self.k.undo(x["nr"])
        self.assertNotIn(x["nr"], [y["nr"] for y in self.L.latest(self.k, "Datenplattform")])

    def test_task_of_a_project_leaves_a_line(self):
        S = server.tasks
        n = S.save(self.k, {"text": "Angebot schreiben", "projekt_id": self.pid})
        S.save(self.k, {"status": "erledigt"}, n)
        S.save(self.k, {"status": "erledigt"}, n)                       # nothing new
        S.save(self.k, {"text": "Privat"})
        self.assertEqual([t for t in self.texts() if t.startswith("Aufgabe")], ["Aufgabe erledigt: Angebot schreiben", "Aufgabe angelegt: Angebot schreiben"])

    def test_nothing_is_stored(self):
        n = self.k.db.total_changes
        self.L.rows(self.k, "Datenplattform")
        self.L.as_text(self.k, "Datenplattform")
        self.assertEqual(self.k.db.total_changes, n)


class GithubUpdate(unittest.TestCase):
    """„Nach Update suchen“ ohne eingetragene Quelle brach mit „Keine Update-Quelle eingestellt“ ab."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.data = self.package("99.0.0")
        self.source, self.error = "", None
        for p in (mock.patch.object(server, "load_cfg", lambda: {"app": {"update_source": self.source}}),
                  mock.patch.object(server, "DATA_DIR", self.dir / "data"),
                  mock.patch.object(gu.urllib.request, "urlopen", self.urlopen)):
            p.start()
            self.addCleanup(p.stop)

    def package(self, version):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("workplace-main/version.txt", version + "\n")
            z.writestr("workplace-main/server.py", "# neu")
        return b.getvalue()

    def urlopen(self, rq, timeout=0, context=None):
        if self.error:
            raise self.error
        if rq.full_url != gu.API_URL:
            return io.BytesIO(self.data)
        return io.BytesIO(json.dumps({"tag_name": "v99.0.0", "assets": [{
            "name": gu.PACKAGE, "size": len(self.data), "digest": "sha256:" + self.sha(),
            "browser_download_url": gu.DOWNLOAD_PREFIX + "v99.0.0/" + gu.PACKAGE}]}).encode())

    def sha(self):
        return hashlib.sha256(self.data).hexdigest()

    def folder(self, version):
        d = self.dir / "paket"
        d.mkdir()
        (d / "version.txt").write_text(version, encoding="utf-8")
        return str(d)

    def test_without_source(self):
        u = server.update_check()
        self.assertTrue(u["newer"])
        self.assertEqual((u["available"], u["source"]), ("99.0.0", "GitHub"))
        src = Path(server.update_folder(u))
        self.assertEqual((src / "version.txt").read_text().strip(), "99.0.0")
        gu.cleanup(server.DATA_DIR)
        self.assertFalse(src.exists())

    def test_folder_first(self):
        self.source = self.folder("98.0.0")
        u = server.update_check()
        self.assertEqual((u["available"], server.update_folder(u)), ("98.0.0", self.source))

    def test_old_or_missing_folder(self):
        for self.source in (self.folder("1.0.0"), str(self.dir / "weg")):
            self.assertEqual(server.update_check()["source"], "GitHub")

    def test_offline(self):
        for self.error, text in ((gu.urllib.error.URLError("weg"), gu.OFFLINE), (TimeoutError(), gu.OFFLINE),
                                 (gu.urllib.error.HTTPError(gu.API_URL, 403, "", {}, None), gu.BUSY),
                                 (gu.urllib.error.HTTPError(gu.API_URL, 500, "", {}, None), gu.UNEXPECTED)):
            u = server.update_check()
            self.assertEqual((u["newer"], u["error"]), (False, text))

    def test_missing_certificate(self):
        """Fehlte das Stammzertifikat, hieß es fälschlich „GitHub ist gerade nicht erreichbar“."""
        self.error = gu.urllib.error.URLError(gu.ssl.SSLCertVerificationError("unable to get local issuer certificate"))
        self.assertEqual(server.update_check()["error"], gu.CERTIFICATE)

    def test_system_certificates(self):
        import certificates
        packages = (Path(server.__file__).parent / "requirements.txt").read_text(encoding="utf-8")
        self.assertTrue("truststore" in packages and "certifi" in packages)
        ts, listed, context = mock.Mock(), mock.Mock(where=lambda: "liste.pem"), mock.Mock()
        with mock.patch.object(certificates.ssl, "_create_default_https_context", None), \
                mock.patch.object(certificates.ssl, "create_default_context", lambda: context):
            with mock.patch.dict(sys.modules, truststore=None, certifi=None):
                self.assertFalse(certificates.use_system())      # ohne die Pakete startet die App trotzdem
                self.assertIs(certificates.ssl._create_default_https_context(), context)
            context.load_verify_locations.assert_not_called()
            with mock.patch.dict(sys.modules, truststore=ts, certifi=listed):
                self.assertTrue(certificates.use_system())
                certificates.ssl._create_default_https_context()
        ts.inject_into_ssl.assert_called_once()
        context.load_verify_locations.assert_called_once_with(cafile="liste.pem")

    def test_automatic_search(self):
        st, told = {}, []
        app = {"update_source": "", "update_every": "weekly"}
        cfg, day = {"app": app}, dt.datetime(2026, 12, 18, 9, 0)
        for p in (mock.patch.object(server, "state_get", lambda: st), mock.patch.object(server, "state_update", lambda f: f(st)),
                  mock.patch.object(server, "ui_refresh_soon", lambda: None),
                  mock.patch.object(server, "push_msg", lambda *a, **k: told.append(a)),
                  mock.patch.dict(server._update_try, at=0.0, busy=False)):
            p.start()
            self.addCleanup(p.stop)
        self.error = TimeoutError()
        server.update_look(day)
        self.assertEqual((st, server.update_due(cfg, day)), ({}, True))        # ohne Netz still, später erneut
        self.error = None
        server.update_look(day)
        self.assertEqual(server.update_waiting(cfg), "99.0.0")
        meeting = {"todays": [{"kind": "prep", "start": "2026-12-18T08:30", "end": "2026-12-18T09:30"}]}
        server.tick_update(cfg, meeting, day)
        self.assertEqual(told, [])
        for _ in range(2):
            server.tick_update(cfg, {}, day)
        self.assertEqual([t[2] for t in told], ["update"])                     # genau einmal gemeldet
        for n, every, due in ((6, "weekly", False), (7, "weekly", True), (1, "daily", True), (29, "monthly", False), (30, "monthly", True), (99, "off", False)):
            app["update_every"] = every
            self.assertEqual(server.update_due(cfg, day + dt.timedelta(days=n)), due, every)
        self.assertEqual(server.update_waiting(cfg), "")                       # ausgeschaltet: kein Hinweis

    def test_damaged_package(self):
        rel, good = gu.latest(), self.data
        for self.data in (good[:-5], good + b"x", bytes([good[0] ^ 1]) + good[1:]):
            with self.assertRaises(gu.UpdateError):
                gu.download(rel, server.DATA_DIR)
            self.assertFalse((server.DATA_DIR / "update").exists())
        self.data = self.package("98.0.0")      # Inhalt passt nicht zur angekündigten Version
        with self.assertRaises(gu.UpdateError):
            gu.download(gu.latest(), server.DATA_DIR)


class ReleaseNotes(unittest.TestCase):
    """Neuerungen nach einem Update: genau einmal, mit allen übersprungenen Versionen, nicht nach einer frischen Installation."""
    TEXT = "# Titel\r\n\r\n## Neu in 2.4.0\r\n\r\nKurz gesagt.\r\n\r\n- **A:** eins\r\n- zwei\r\n\r\n## Neu in 2.3.10\r\n- drei\r\n## Neu in 2.3.9: Untertitel\r\n- vier\r\n## Lizenz\r\n- fünf\r\n"

    def start(self, version, state, config='{"vault_path": "/tmp/x"}', backups=()):
        """Startet mit diesem Stand und liefert die gezeigten Versionen, None heißt: kein Fenster."""
        d = Path(tempfile.mkdtemp(prefix="wp-release-"))
        (d / "LIESMICH.md").write_bytes(self.TEXT.encode("utf-8"))
        (d / "config.json").write_text(config, encoding="utf-8")
        (d / "state.json").write_text(json.dumps(state), encoding="utf-8")
        for name, v in backups:
            (d / "backup" / name).mkdir(parents=True)
            (d / "backup" / name / "version.txt").write_text(v + "\n", encoding="utf-8")
        for target, key, value in ((server, "APP_DIR", d), (server, "DATA_DIR", d), (server, "STATE_PATH", d / "state.json"),
                                   (server, "VERSION", version), (c, "CONFIG_PATH", d / "config.json")):
            p = mock.patch.object(target, key, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(setattr, server, "_release_since", None)
        server.release_notes_start()
        return [r["version"] for r in server.release_list(server._release_since)] if server.release_notes_pending() else None

    def test_shows_all_skipped_versions(self):
        self.assertEqual(self.start("2.4.0", {"release_seen": "2.3.9"}), ["2.4.0", "2.3.10"])

    def test_pending_until_closed(self):
        self.assertEqual(self.start("2.4.0", {"release_seen": "2.3.10"}), ["2.4.0"])
        server.release_notes_start()
        self.assertTrue(server.release_notes_pending())
        server.release_notes_seen()
        self.assertFalse(server.release_notes_pending())
        server.release_notes_start()
        self.assertFalse(server.release_notes_pending())

    def test_fresh_installation_shows_nothing(self):
        self.assertIsNone(self.start("2.4.0", {}, config="{}"))
        self.assertEqual(server.state_get()["release_seen"], "2.4.0")

    def test_first_update_without_stored_version(self):
        self.assertEqual(self.start("2.4.0", {}), ["2.4.0"])
        self.assertEqual(self.start("2.4.0", {}, backups=[("programm-20260101-080000", "2.0.0"), ("programm-20260201-080000", "2.3.9")]), ["2.4.0", "2.3.10"])

    def test_same_older_and_undescribed_version(self):
        self.assertIsNone(self.start("2.4.0", {"release_seen": "2.4.0"}))
        self.assertIsNone(self.start("2.3.9", {"release_seen": "2.4.0"}))
        self.assertEqual(server.state_get()["release_seen"], "2.3.9")      # nach dem Rückweg zählt das nächste Update wieder
        self.assertIsNone(self.start("2.4.1", {"release_seen": "2.4.0"}))

    def test_parse_sections(self):
        L = server.release_notes.parse(self.TEXT)
        self.assertEqual(L[0], {"version": "2.4.0", "intro": ["Kurz gesagt."], "items": ["**A:** eins", "zwei"]})
        self.assertEqual((L[2]["intro"], L[2]["items"]), (["Untertitel"], ["vier"]))

    def test_current_version_is_described_and_translated(self):
        root = Path(c.__file__).resolve().parent
        L = server.release_notes.parse((root / "LIESMICH.md").read_text(encoding="utf-8"))
        self.assertEqual(L[0]["version"], (root / "version.txt").read_text(encoding="utf-8").strip())
        en = (root / "web" / "i18n" / "en.js").read_text(encoding="utf-8")
        self.assertEqual([x for x in L[0]["intro"] + L[0]["items"] if json.dumps(x, ensure_ascii=False) + ":" not in en], [], "Neuerung ohne Übersetzung in en.js")



class FilesOnce(Basis):
    """2.7.0: Die früheren Dateien werden dort gelesen, wo sie liegen. Danach schreibt work/place sie aus der Datenbank."""
    def test_promises_events_and_posts_from_their_folders(self):
        with K.Kern(self.v, create=True) as k:
            k.save("person", {"name": "Erika Musterfrau"})
        self.notiz("System/Briefings/Zusagen.md", "# Zusagen\n\n## Offen\n- [ ] **Ich → Erika Musterfrau:** Bericht schicken · bis 30.12.2026\n- [ ] **Erika Musterfrau → Ich:** Zahlen liefern · [[Tage/Runde]]\n- [ ] Zeile ohne Namen\n")
        self.notiz("Tage/Runde.md", "Erika Musterfrau liefert die Zahlen.\n")
        self.notiz("System/Veranstaltungen.md", "## Veranstaltungen\n\n| Von | Bis | Veranstaltung | Ort | Status |\n|---|---|---|---|---|\n| 2027-03-01 | | Fachtag Beispiel | Musterstadt | dabei |\n")
        self.notiz("System/Social Media/Texte/Workplace Beiträge.md", "Stand: 2026-12-01\n\n## Eine Idee\n- status: offen\n\nText\n")
        cfg = {"vault_path": str(self.v)}
        with mock.patch.object(server.workplace, "kern_on", lambda v: True), mock.patch.object(server, "kanban_get", lambda: {"cols": []}), mock.patch.object(server, "state_get", lambda: {}), mock.patch.object(server, "state_update", lambda f: None), mock.patch.object(server, "save_cfg_patch", lambda p: None):
            server.files_once(cfg, self.v)
            self.assertIsNone(server.files_once(cfg, self.v))
        with K.Kern(self.v) as k:
            q = lambda sql: [tuple(r) for r in k.db.execute(sql)]
            self.assertEqual(q("SELECT a.text, a.status, a.frist, t.role FROM aufgabe a JOIN task_person t ON t.aufgabe_nr = a.nr ORDER BY a.nr"), [("Bericht schicken", "offen", "2026-12-30", "gets"), ("Zahlen liefern", "wartet", "", "does")])
            self.assertEqual(q("SELECT title, status FROM event"), [("Fachtag Beispiel", "dabei")])
            self.assertEqual(q("SELECT title FROM post"), [("Eine Idee",)])
            self.assertEqual((q("SELECT path FROM document d JOIN aufgabe a ON a.document_id = d.id"), server.tasks_note.differences(k, [], self.v)), ([("Tage/Runde.md",)], []))      # die Zusage kennt ihre Notiz, hatte dort aber nie eine Zeile
            self.assertIn("Zeile ohne Namen", q("SELECT v FROM meta WHERE k = 'files_taken_over'")[0][0])


class IssuedFilesStay(Basis):
    """2.24.0: Jede Dateizeile hat dasselbe Menü. Eine gestellte Rechnung und ein verschicktes Angebot kommen darüber nicht in den Papierkorb."""
    def test_trash_refuses_what_the_client_has(self):
        self.notiz("Projekte/Stadt Musterstadt/Dokumente/Rechnung.pdf", "x")
        self.notiz("Projekte/Stadt Musterstadt/Dokumente/Entwurf.pdf", "x")
        cfg = {"vault_path": str(self.v), "app": {}}
        with K.Kern(self.v, create=True) as k:
            issued = lambda k, rel: "Das ist eine gestellte Rechnung." if rel.endswith("Rechnung.pdf") else ""
            with mock.patch.object(server.workplace, "kern_on", lambda v: True), mock.patch.object(server.workplace, "kern_read", lambda v, f: f(k)), mock.patch.object(server.filing, "frozen", issued), \
                    mock.patch.object(server.workplace, "trash_move", side_effect=lambda v, c, rel, label: {"trash": rel}) as moved:
                with self.assertRaises(server.c.Conflict):
                    server.wp_act(cfg, {"op": "trash", "path": "Projekte/Stadt Musterstadt/Dokumente/Rechnung.pdf"})
                self.assertFalse(moved.called)
                server.wp_act(cfg, {"op": "trash", "path": "Projekte/Stadt Musterstadt/Dokumente/Entwurf.pdf"})
                self.assertTrue(moved.called)


class PlaceWithoutProject(Basis):
    """2.24.0: The folder suggested for a document without a project must also be accepted. It lies in the folder of work/place, everything beside it stays shut."""
    def test_suggested_folder_is_accepted(self):
        for paths in (server.c.WP_PATHS, server.c.DEFAULT_PATHS):
            with mock.patch.dict(server.c.PATHS, paths):
                place = server.filing.guess(self.v, [], "Kurzes Papier")["dir"]
                self.assertEqual(server.filing.check(self.v, place), place)
                self.assertTrue(server.filing.shut(paths["cockpit"]))
                self.assertTrue(server.filing.shut(paths["cockpit"] + "/Papierkorb"))


class SimilarNames(Basis):
    """Every way to a new person asks first when somebody is nearly called the same (entries.py)."""
    WAYS = [("/api/v3/person/save", {"create": True, "name": "Anna Webr"}), ("/api/v2/wp/act", {"op": "person_add", "name": "Anna Webr"}),
            ("/api/v3/kern/do", {"op": "save", "typ": "person", "data": {"name": "Anna Webr"}}), ("/api/v3/kern/do", {"op": "save", "typ": "termin", "data": {"titel": "Runde"}, "neu": ["Anna Webr"]}),
            ("/api/v3/luecken/save", {"rows": [{"typ": "projekt", "data": {}, "neu": ["Anna Webr"]}]})]

    def setUp(self):
        super().setUp()
        self.k = K.Kern(self.v, create=True)
        self.k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
        self.k.save("person", {"name": "Anna Weber", "email": "anna@example.org"})

    def test_every_way_asks(self):
        for path, req in self.WAYS:
            with self.assertRaises(entries.SimilarNames) as asked:
                entries.check_names(self.k, path, req)
            self.assertEqual(asked.exception.names, [{"name": "Anna Webr", "like": ["Anna Weber"]}], path)
            entries.check_names(self.k, path, dict(req, names_ok=["Anna Webr"]))

    def test_no_question_for_known_and_different_names(self):
        for name in ("Anna Weber", "anna weber", "Jonas Musterfeld"):
            entries.check_names(self.k, "/api/v3/person/save", {"create": True, "name": name})
        entries.check_names(self.k, "/api/v3/person/save", {"name": "Anna Webr"})               # a change, nobody new

    def test_known_person_gets_only_what_is_missing(self):
        self.k.save("projekt", {"name": "Datenplattform", "kunde": "Stadt Musterstadt", "phase": "Beauftragt"})
        r = entries.save_person(self.k, {"name": "Anna Weber", "email": "neu@example.org", "telefon": "0", "organisation": "Musterbüro", "funktion": "Moderation", "project": "Datenplattform", "side": "partner", "role": "Leitung"})
        now = self.k.view("person", self.k.get("person", r["id"]))
        self.assertEqual((r["created"], r["kept"], now["email"], now["telefon"], now["organisation"], now["funktion"]), (False, ["E-Mail"], "anna@example.org", "0", "Musterbüro", "Moderation"))
        self.assertEqual([tuple(x) for x in self.k.db.execute("SELECT side, role FROM team_member WHERE person_id = ?", (r["id"],))], [("partner", "Leitung")])

    def test_all_or_nothing(self):
        with self.assertRaises(Exception):
            entries.save_person(self.k, {"name": "Jonas Musterfeld", "project": "Gibt es nicht"})
        self.assertIsNone(self.k.find("Jonas Musterfeld", "person")[1])


class DuplicateOrganisations(Basis):
    """2.27.0: the same organisation under two names is found, merged and taken apart again. A second entry is not created without asking."""
    OLD, NEW = "Beispielministerium für Verkehr und Bauen", "Beispielministerium für Verkehr, Bauen und Digitales"

    def setUp(self):
        super().setUp()
        self.k = K.Kern(self.v, create=True)
        self.addCleanup(self.k.close)
        s = self.k.save
        s("organisation", {"name": "Musterbüro", "art": "intern"})
        self.a = s("organisation", {"name": self.OLD, "art": "kunde", "kurz": "BM", "ort": "Musterstadt", "telefon": "0000 1", "notiz": "Pforte Nord."})
        self.b = s("organisation", {"name": self.NEW, "art": "kunde", "website": "example.org", "notiz": "Neuer Zuschnitt."})
        s("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
        s("organisation", {"name": "Landkreis Musterstadt", "art": "kunde"})
        self.p = [s("projekt", {"name": n, "kunde": o}) for n, o in (("Strategie", self.OLD), ("Leitbild", self.OLD), ("Register", self.NEW), ("Altprojekt", self.NEW), ("Bauakte", "Stadt Musterstadt"))]
        self.k.delete("projekt", self.p[3])
        both = s("person", {"name": "Erika Musterfrau", "organisation": self.NEW, "weitere": [self.OLD + ": Referatsleitung"]})
        s("person", {"name": "Alex Beispiel", "organisation": self.NEW, "funktion": "Referent"})
        self.both = both
        for i, (pid, client) in enumerate(((self.p[0], None), (self.p[2], None), (self.p[4], self.b))):
            self.k.db.execute("INSERT INTO contract (id, projekt_id, position, name, client_id) VALUES (?,?,1,'Hauptauftrag',?)", ("con-%d" % i, pid, client))
        self.k.db.execute("INSERT INTO contract (id, projekt_id, position, name, client_id) VALUES ('con-9', ?, 2, 'Zusatz', ?)", (self.p[0], self.b))
        self.k.db.commit()

    def state(self):
        t = lambda q: [tuple(r) for r in self.k.db.execute(q)]
        return [t("SELECT id, name, art, kurz, ort, website, telefon, notiz, geloescht IS NULL FROM organisation ORDER BY id"), t("SELECT id, kunde_id FROM projekt ORDER BY id"),
                t("SELECT * FROM zugehoerig ORDER BY id"), t("SELECT * FROM alias ORDER BY 1, 3"), t("SELECT id, client_id FROM contract ORDER BY id")]

    def test_finds_only_the_real_pair(self):
        self.assertEqual([(a["name"], b["name"], why) for a, b, why in self.k.duplicate_orgs()], [(self.NEW, self.OLD, "name")])
        same, other = K.org_names_alike, self.assertFalse
        for a, b in (("Musterstadt", "Stadt Musterstadt"), ("Beispiel GmbH", "Beispiel AG"), ("Digitalagentur Nord", "Digitalagentr Nord"), ("Landeshauptstadt Musterstadt", "Stadt Musterstadt")):
            self.assertTrue(same(a, b), (a, b))
        for a, b in (("Stadt Musterstadt", "Landkreis Musterstadt"), ("Schule 1 Ost", "Schule 2 Ost"), ("Musterdorf", "Musterstadt"), ("Region Beispiel", "Stadt Beispiel"), ("Verein Muster", "Verein Muster für Kultur Nord")):
            other(same(a, b), (a, b))
        x = lambda name, kurz="": {"name": name, "kurz": kurz, "alias": []}
        self.assertEqual(K.orgs_alike(x("Amt für Statistik", "AfS"), x("Statistikbehörde", "AFS")), "short")
        self.assertEqual(K.orgs_alike(x("Stadt Beispiel", "BSP"), x("Landkreis Beispiel", "BSP")), "")

    def test_merge_takes_everything_along(self):
        rid = self.k.merge_orgs(self.NEW, self.OLD, self.NEW)
        o = self.k.get("organisation", rid)
        self.assertEqual((rid, o["name"], o["kurz"], o["website"], o["notiz"]), (self.a, self.NEW, "BM", "example.org", "Pforte Nord.\n\nNeuer Zuschnitt."), "the fuller entry stays, the chosen name holds")
        self.assertEqual(self.k.find(self.OLD, "organisation")[1]["id"], self.a, "the former name still leads there")
        self.assertEqual({self.k.get("projekt", p)["kunde_id"] for p in self.p[:4]}, {self.a})
        self.assertEqual([tuple(r) for r in self.k.db.execute("SELECT organisation_id, funktion, main FROM zugehoerig WHERE person_id = ?", (self.both,))], [(self.a, "Referatsleitung", 1)])
        self.assertEqual({r[0]: r[1] for r in self.k.db.execute("SELECT id, client_id FROM contract")}, {"con-0": None, "con-1": None, "con-2": self.a, "con-9": self.a})
        self.assertEqual(self.k.duplicate_orgs(), [])
        with self.assertRaises(K.KernFehler):
            self.k.save("organisation", {"name": self.OLD})

    def test_undo_restores_everything(self):
        for name in (self.OLD, self.NEW, ""):
            before = self.state()
            self.k.merge_orgs(self.OLD, self.NEW, name)
            self.k.undo(self.k.protokoll(1)[0]["nr"])
            self.assertEqual(self.state(), before, name)

    def test_logo_comes_along_and_goes_back(self):
        kept, gone = (self.k._logo(i) for i in (self.a, self.b))
        kept.parent.mkdir(parents=True)
        files = lambda: {f.name: f.read_bytes() for f in kept.parent.iterdir()}
        merge = lambda: self.k.merge_orgs(self.OLD, self.NEW, self.NEW)
        undo = lambda: self.k.undo(next(r["nr"] for r in self.k.protokoll(9) if r["aktion"] == "zusammengeführt" and not r["zurueck"]))
        gone.write_bytes(b"new")
        merge()
        self.assertEqual(files(), {kept.name: b"new"}, "only the dropped entry had one: it comes along")
        undo()
        self.assertEqual(files(), {gone.name: b"new"})
        merge()
        kept.write_bytes(b"changed since")
        undo()
        self.assertEqual(files(), {kept.name: b"changed since"}, "a logo chosen after the merge stays where it is")
        gone.write_bytes(b"new")
        both = files()
        merge()
        self.assertEqual(files(), both, "both had one: the kept entry keeps its own, nothing is lost")
        undo()
        self.assertEqual(files(), both)
        kept.unlink()
        before = self.state()
        with mock.patch("os.rename", side_effect=PermissionError("in use")), self.assertRaises(c.Conflict):
            merge()
        self.assertEqual((self.state(), files()), (before, {gone.name: b"new"}), "a locked picture leaves everything as it was")

    def test_refuses_own_and_same_and_foreign_name(self):
        for args in (("Musterbüro", self.OLD, ""), (self.OLD, self.OLD, ""), (self.OLD, "Gibt es nicht", ""), (self.OLD, self.NEW, "Ganz anders")):
            before = self.state()
            with self.assertRaises(K.KernFehler):
                self.k.merge_orgs(*args)
            self.assertEqual(self.state(), before)

    def test_every_way_asks_before_a_second_entry(self):
        near = "Beispielministerium für Vekehr und Bauen"
        ways = [("/api/v3/org/save", {"create": True, "name": near, "art": "kunde", "email": "post@example.org"}), ("/api/v2/wp/act", {"op": "kunde_new", "name": near}),
                ("/api/v3/kern/do", {"op": "save", "typ": "organisation", "data": {"name": near}}), ("/api/v3/person/save", {"create": True, "name": "Kim Muster", "side": "client", "organisation": near})]
        for path, req in ways:
            with self.assertRaises(entries.SimilarNames) as asked:
                entries.check_names(self.k, path, req)
            self.assertEqual((asked.exception.names[0]["typ"], self.OLD in asked.exception.names[0]["like"]), ("organisation", True), path)
            entries.check_names(self.k, path, dict(req, names_ok=[near]))
        entries.check_names(self.k, "/api/v3/org/save", {"create": True, "name": "Gemeinde Musterstadt"})
        r = entries.known_org(self.k, "/api/v3/org/save", dict(ways[0][1], name=self.OLD, same_as={near: self.OLD}))
        self.assertEqual((r["id"], r["created"], self.k.get("organisation", self.a)["email"]), (self.a, False, "post@example.org"))
        self.assertIsNone(entries.known_org(self.k, "/api/v3/org/save", {"create": True, "name": "Neu"}))

    def test_ai_does_not_create_a_second_entry(self):
        near = "Beispielministerium Verkehr und Bauen"
        with self.assertRaises(K.KernFehler):
            self.k.neu_pruefen("Landeshauptstadt Musterstadt", "organisation")
        self.k.neu_pruefen("Gemeinde Musterstadt", "organisation")
        self.k.merge_orgs(self.OLD, self.NEW, self.OLD)
        kim = self.k.save("person", {"name": "Kim Muster"})
        with self.assertRaises(K.KernFehler):
            server.angaben_setzen(self.k, "person", kim, {"organisation": near}, "Ergänzt")
        _, info = server.angaben_setzen(self.k, "person", kim, {"organisation": near}, "Ergänzt", {near})
        self.assertEqual((self.k.view("person", self.k.get("person", kim))["organisation"], len(self.k.rows("organisation"))), (self.OLD, 4))
        self.assertIn(self.OLD, info[0])


class TaskMatch(Basis):
    """2.7.0: Projekt für Aufgaben ohne Projekt vorschlagen, doppelte Aufgaben finden."""
    def setUp(self):
        super().setUp()
        self.k = K.Kern(self.v, create=True)
        self.addCleanup(self.k.close)
        for n in ("Stadt Musterstadt", "Landkreis Beispiel"):
            self.k.save("organisation", {"name": n, "art": "kunde"})
        self.p = {n: self.k.save("projekt", {"name": n, "kunde": o}) for n, o in (("Datenplattform", "Stadt Musterstadt"), ("Leitbild", "Landkreis Beispiel"))}
        self.k.save("person", {"name": "Erika Musterfrau"})

    def task(self, text, **more):
        return server.tasks.save(self.k, dict({"text": text}, **more))

    def view(self):
        return task_match.view(self.k, [])

    def test_project_out_of_name_client_and_person(self):
        self.k.link("Leitbild", "Erika Musterfrau")
        erika = self.k.find("Erika Musterfrau", "person")[1]["id"]
        a, b, x, n = self.task("Datenplattform: Liste abstimmen"), self.task("Rückruf bei der Musterstadt"), self.task("Protokoll schicken", people={"gets": [erika]}), self.task("Zahnarzt anrufen")
        self.task("Mit Projekt", projekt_id=self.p["Leitbild"])
        self.assertEqual({r["tid"]: (r["projekt"], r["sure"]) for r in self.view()["projects"]}, {a: ("Datenplattform", True), b: ("Datenplattform", False), x: ("Leitbild", False), n: ("", False)})
        self.assertEqual(task_match.count(self.k, []), 3)

    def test_two_projects_are_no_suggestion(self):
        self.k.save("projekt", {"name": "Bürgerportal", "kunde": "Landkreis Beispiel"})
        self.task("Datenplattform mit dem Bürgerportal abgleichen")
        r = self.view()["projects"][0]
        self.assertEqual((r["projekt"], r["sure"]), ("", False))
        self.assertIn("Mehrere Projekte", r["why"])

    def test_a_no_is_remembered(self):
        a = self.task("Datenplattform: Liste abstimmen")
        task_match.refuse(self.k, a, self.p["Datenplattform"])
        self.assertEqual([r["projekt"] for r in self.view()["projects"]], [""])
        task_match.refuse(self.k, a)
        self.assertEqual(self.view()["projects"], [])

    def test_assign_and_take_back(self):
        a = self.task("Datenplattform: Liste abstimmen")
        nrs = task_match.assign(self.v, CFG, self.k, [(a, self.p["Datenplattform"])])
        self.assertEqual(server.tasks.get(self.k, a)["projekt"], "Datenplattform")
        server.tasks_note.undo(self.v, CFG, self.k, nrs)
        self.assertEqual(server.tasks.get(self.k, a)["projekt"], "")

    def test_same_task_twice(self):
        a = self.task("Bericht zur Bürgerbeteiligung an den Haushaltsausschuss senden")
        b = self.task("Bericht Bürgerbeteiligung Haushaltsausschuss", frist="2027-01-09", projekt_id=self.p["Leitbild"])
        self.task("Raum für den Haushaltsausschuss buchen")
        self.assertEqual([(x["keep"]["tid"], x["drop"]["tid"]) for x in self.view()["same"]], [(b, a)])
        nrs = task_match.merge(self.v, CFG, self.k, b, a)
        self.assertEqual((self.view()["same"], bool(server.tasks.get(self.k, a)["geloescht"])), ([], True))
        server.tasks_note.undo(self.v, CFG, self.k, nrs)
        task_match.refuse(self.k, a, same_as=b)
        self.assertEqual(self.view()["same"], [])

    def test_merge_fills_gaps_only(self):
        erika = self.k.find("Erika Musterfrau", "person")[1]["id"]
        a, b = self.task("Bericht senden", frist="2027-01-05"), self.task("Bericht senden", frist="2027-01-09", geplant="2027-01-04", people={"gets": [erika]})
        task_match.merge(self.v, CFG, self.k, a, b)
        x = server.tasks.get(self.k, a)
        self.assertEqual((x["frist"], x["geplant"], server.tasks.names(x, "gets")), ("2027-01-05", "2027-01-04", ["Erika Musterfrau"]))
        self.assertRaises(K.KernFehler, task_match.merge, self.v, CFG, self.k, a, b)

    def test_two_projects_or_two_people_are_two_tasks(self):
        self.task("Bericht senden", projekt_id=self.p["Leitbild"])
        self.task("Bericht senden", projekt_id=self.p["Datenplattform"])
        self.assertEqual(self.view()["same"], [])


class Periods(unittest.TestCase):
    """Board, „Heute“ und Handy ordnen eine Aufgabe nach demselben Tag und denselben Grenzen."""
    COLS = [dict(x) for x in server.KANBAN_COLS]

    def test_every_day_belongs_to_one_period(self):
        for start in ("2026-12-29", "2027-01-02", "2027-01-03", "2027-01-28", "2026-12-10", "2028-02-28"):
            today = dt.date.fromisoformat(start)
            P = tasks.periods(today)
            self.assertEqual([p["id"] for p in P], ["week", "next", "month", "year"])
            day = today
            for p in P:
                self.assertEqual(p["from"], (day + dt.timedelta(days=1)).isoformat(), (start, p))
                self.assertLessEqual(p["from"], p["to"], (start, p))
                day = dt.date.fromisoformat(p["to"])
        self.assertEqual([p["to"] for p in tasks.periods(dt.date(2026, 12, 29))], ["2027-01-03", "2027-01-10", "2027-01-31", "2027-12-31"])

    def test_planned_day_comes_before_due_date(self):
        today, base = dt.date(2026, 12, 29), {"status": "offen", "spalte": "", "geplant": "", "frist": "2026-12-28"}
        self.assertEqual(tasks.column(base, self.COLS, today), "woche")
        moved = dict(base, geplant=tasks_note.plan_days(today)["next"].isoformat())
        self.assertEqual((moved["geplant"], tasks.column(moved, self.COLS, today)), ("2027-01-08", "next_week"))
        self.assertEqual(tasks.column(moved, [x for x in self.COLS if x["id"] != "next_week"], today), "backlog")
        for col in ("woche", "next_week"):              # hineingezogen steht die Karte auch dort, die Frist bleibt
            out = tasks.to_column(base if col == "next_week" else moved, col, self.COLS, today)
            self.assertNotIn("frist", out)
            self.assertEqual(tasks.column(dict(base, **out), self.COLS, today), col)

    def test_overdue_means_the_same_everywhere(self):
        import mobil
        now, z = dt.datetime(2026, 12, 29, 9), {"mine": True, "text": "Entwurf schicken", "person": "Alex Beispiel", "due": "2026-12-20", "id": "A-1"}
        for sched, late in (("", True), ("2026-12-28", True), ("2026-12-29", False), ("2027-01-08", False)):
            data = {"zusall": [dict(z, sched=sched)]}
            self.assertEqual(tasks.late(data["zusall"][0], "2026-12-29"), late, sched)
            self.assertEqual(bool(server.meldung_text("zusagen", data, now)), late, sched)
            self.assertEqual("seit 20.12." in mobil.status_md(data, None, [], [], now), late, sched)
        self.assertFalse(tasks.due_now(dict(z, due="2026-12-29", sched="2027-01-08"), "2026-12-29"))

    def test_next_week_joins_an_older_board_and_stays_removed(self):
        st = {"kanban": {"cols": [{"id": "backlog", "name": "Backlog"}, {"id": "woche", "name": "Woche"}, {"id": "eigene", "name": "Eigene"}]}}
        with mock.patch.object(server, "state_get", lambda: st), mock.patch.object(server, "state_update", lambda f: f(st)), mock.patch.object(server.workplace, "kern_on", lambda v: False), mock.patch.object(server, "load_cfg", lambda: {}):
            ids = lambda: [x["id"] for x in server.kanban_get()["cols"]]
            self.assertEqual(ids(), ["backlog", "woche", "next_week", "eigene"])
            server.kanban_set({}, {"cols": [x for x in server.kanban_get()["cols"] if x["id"] != "next_week"]})
            self.assertEqual(ids(), ["backlog", "woche", "eigene"])
            server.kanban_set({}, {"cols": server.kanban_get()["cols"] + [{"id": "next_week", "name": "Nächste Woche"}]})
            self.assertEqual(ids(), ["backlog", "woche", "eigene", "next_week"])


class TaskPeople(Basis):
    """2.22.0: Wer eine Aufgabe erledigt, entscheidet über „Wartet“, gleich an welcher Stelle die Person eingetragen wird."""
    def setUp(self):
        super().setUp()
        self.k = K.Kern(self.v, create=True)
        self.addCleanup(self.k.close)
        self.kim, self.me = (self.k.save("person", {"name": n}) for n in ("Kim Muster", "Alex Beispiel"))
        before = list(c.SELF_NAMES)
        c.SELF_NAMES[:] = ["Alex Beispiel"]
        self.addCleanup(lambda: c.SELF_NAMES.__setitem__(slice(None), before))

    def save(self, tid=None, **data):
        return server.tasks.save(self.k, data, tid)

    def seen(self, tid):
        t = server.tasks.get(self.k, tid)
        x = server.tasks_note.card(t, dt.date.today())
        return t["status"], x["mine"], x["does"], x["col"] == "hold"

    def test_somebody_else_does_it(self):
        a = self.save(text="Liste schicken")
        self.save(a, people={"does": [self.kim]})
        self.assertEqual(self.seen(a), ("wartet", False, ["Kim Muster"], True))
        self.save(a, people={"does": []})
        self.assertEqual(self.seen(a), ("offen", True, [], False))
        self.assertEqual(self.seen(self.save(text="Bericht", people={"does": [self.kim]}))[0], "wartet")

    def test_the_user_waits_for_nobody(self):
        a = self.save(text="Liste schicken", people={"does": [self.me]})
        self.assertEqual(self.seen(a), ("offen", True, [], False))
        self.save(a, people={"does": [self.kim]})
        self.save(a, people={"does": [self.me]})
        self.assertEqual(self.seen(a), ("offen", True, [], False))
        self.assertFalse(server.tasks.is_promise(server.tasks.get(self.k, self.save(text="Bericht", people={"gets": [self.me]}))))

    def test_a_chosen_state_wins(self):
        a = self.save(text="Liste schicken", people={"does": [self.kim]}, status="in Arbeit")
        self.assertEqual(self.seen(a)[0], "in Arbeit")
        self.save(a, people={"does": [self.me]})
        self.assertEqual(self.seen(a)[0], "in Arbeit")
        b = self.save(text="Bericht", status="wartet")
        self.save(b, people={"about": [self.kim]})
        self.assertEqual(self.seen(b)[0], "wartet")

    def test_undo_brings_state_and_people_back(self):
        a = self.save(text="Liste schicken")
        self.save(a, people={"does": [self.kim]})
        server.tasks.undo(self.k, dict(self.k.db.execute("SELECT * FROM protokoll ORDER BY nr DESC LIMIT 1").fetchone()))
        self.assertEqual(self.seen(a), ("offen", True, [], False))


class TaskSplit(unittest.TestCase):
    """2.5.2: Eine Zeile mit mehreren Aufgaben ließ sich nur im Ganzen abhaken."""
    LUMP = "- [ ] #zusage an [[Erika Musterfrau]] Botschaft ausarbeiten (Diktat vom 20.12., dazu Strategie für Musterstadt und E-Mail an Muster; Wortlaut nicht mehr belegt) 📅 2026-12-24"

    def setUp(self):
        paths = dict(c.PATHS)
        self.addCleanup(lambda: (c.PATHS.clear(), c.PATHS.update(paths)))

    def vault(self, line):
        v = Path(tempfile.mkdtemp())
        (v / "Projekte" / "Stadt" / "P").mkdir(parents=True)
        p = v / "Projekte" / "Stadt" / "P" / "P.md"
        p.write_text("# Liste\n\n" + line + "\n- [ ] Danach\n", encoding="utf-8")
        k = K.Kern(v, create=True)
        self.addCleanup(k.close)
        for n in ("Erika Musterfrau", "Alex Beispiel"):
            k.save("person", {"name": n})
        c.PATHS.update(c.WP_PATHS)
        server.tasks_note.read(v, CFG, k, quiet=0, own=lambda t: True)
        return v, k, lambda: p.read_text(encoding="utf-8").split("\n")

    def test_suggestions(self):
        S = lambda t: server.task_split.suggest(t)[0]
        self.assertEqual(server.task_split.parts(self.LUMP), {"parts": ["Botschaft ausarbeiten", "Strategie für Musterstadt", "E-Mail an Muster"], "note": "Diktat vom 20.12.; Wortlaut nicht mehr belegt"})
        self.assertEqual(S("Web-App als Datei und Strategie als PDF schicken, Folgetermin in drei Wochen vereinbaren"), ["Web-App als Datei und Strategie als PDF schicken", "Folgetermin in drei Wochen vereinbaren"])
        self.assertEqual(S("Folien schicken; Raum buchen"), ["Folien schicken", "Raum buchen"])
        for one in ("Folien und Tabelle schicken, danach prüft Erika kritisch", "Daten prüfen, auswerten und aufbereiten", "Mit Anna, Jan und Lisa die Folien durchgehen",
                    "Papier schreiben, um den Vorschlag zu erklären", "Workshop vorbereiten (Rollen, Gremien, Raum buchen)", "Nach dem Status fragen, kurzer Abgleich zu dritt", "Rückruf", ""):
            self.assertLess(len(S(one)), 2, one)

    def test_every_part_keeps_people_and_dates(self):
        v, k, L = self.vault(self.LUMP)
        p, before = server.task_split.parts(self.LUMP), L()
        r = server.task_split.split(v, CFG, k, "A-1", p["parts"], p["note"])
        line = "- [ ] #zusage an [[Erika Musterfrau]] %s 📅 2026-12-24 🆔 %s"
        self.assertEqual(L()[2:6], [line % ("Botschaft ausarbeiten (Diktat vom 20.12.; Wortlaut nicht mehr belegt)", "A-1"), line % ("Strategie für Musterstadt", r["tids"][1]), line % ("E-Mail an Muster", r["tids"][2]), before[3]])
        self.assertEqual(server.task_split.view(server.tasks.get(k, "A-1")["text"])["tasks"], 0)      # danach nicht noch einmal vorschlagen
        server.tasks_note.undo(v, CFG, k, r["undo"])
        self.assertEqual(L(), before)

    def test_task_keeps_links_and_subtasks(self):
        v, k, L = self.vault("- [ ] Folien an [[Erika Musterfrau|Erika]] schicken, Raum buchen\n    - [ ] Unterpunkt")
        r = server.task_split.split(v, CFG, k, "A-1", ["Folien an Erika schicken", "Raum buchen"])
        self.assertEqual([x.split(" 🆔")[0] for x in L()[2:6]], ["- [ ] Folien an [[Erika Musterfrau|Erika]] schicken", "    - [ ] Unterpunkt", "- [ ] Raum buchen", "- [ ] Danach"])
        self.assertEqual(server.tasks.names(server.tasks.get(k, r["tids"][1]), "about"), ["Erika Musterfrau"])

    def test_refusals_change_nothing(self):
        v, k, L = self.vault(self.LUMP)
        before = L()
        for tid, parts in (("A-1", ["nur eine", " "]), ("A-99", ["a b", "c d"]), ("A-1", ["x" * 500, "c d"])):
            self.assertRaises(c.Conflict, server.task_split.split, v, CFG, k, tid, parts)
        server.tasks.save(k, {"status": "erledigt"}, "A-1")
        self.assertRaises(c.Conflict, server.task_split.split, v, CFG, k, "A-1", ["a b", "c d"])
        self.assertEqual(L(), before)

    def test_rule_reaches_own_job_texts(self):
        own = server.DATA_DIR / "routinen"
        own.mkdir(parents=True, exist_ok=True)
        (own / "morgenbriefing.md").write_text("Eigener Auftrag", encoding="utf-8")
        try:
            t = server.routine_prompt("morgenbriefing")
        finally:
            (own / "morgenbriefing.md").unlink()
        self.assertTrue(t.startswith("Eigener Auftrag") and "Eine Aufgabe je Zeile" in t and "## Neue Zusagen" in t)
        self.assertNotIn("Eine Aufgabe je Zeile", server.routine_prompt("wochenabschluss"))

    def test_jobs_leave_the_head_of_project_notes_alone(self):
        own, was, load, cfg = server.DATA_DIR / "routinen", c.WORKPLACE, server.load_cfg, server.load_cfg()
        own.mkdir(parents=True, exist_ok=True)
        (own / "sprachnotizen.md").write_text("Statusänderungen in die Projektnotiz", encoding="utf-8")
        server.load_cfg = lambda: cfg          # the real one sets c.WORKPLACE from the settings
        try:
            c.WORKPLACE = True
            with_database = [server.routine_prompt(n) for n in ("sprachnotizen", "diktat", "morgenbriefing")]
            c.WORKPLACE = False
            without = server.routine_prompt("sprachnotizen")
        finally:
            c.WORKPLACE, server.load_cfg = was, load
            (own / "sprachnotizen.md").unlink()
        self.assertEqual([server.workplace.HEAD_RULE.strip() in t for t in with_database + [without]], [True, True, False, False])


class NoteSaveTest(unittest.TestCase):
    """While a note is open in the editor, work/place may add the numbers of new tasks. Saving keeps them, any other change stays a conflict."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.vault = Path(self.dir.name) / "Vault"
        (self.vault / "Notizen").mkdir(parents=True)
        self.note = self.vault / "Notizen" / "Beispiel.md"
        self.cfg = dict(server.load_cfg())
        self.was = server.ui_refresh_soon
        server.ui_refresh_soon = lambda *a, **k: None

    def tearDown(self):
        server.ui_refresh_soon = self.was
        self.dir.cleanup()

    def open(self, text):
        self.note.write_bytes(text.encode("utf-8"))
        os.utime(self.note, (1_700_000_000, 1_700_000_000))
        return self.note.stat().st_mtime

    def step(self, old, new):
        """what tasks_note.read does: write the note and remember the step"""
        before, stamp = self.read().split("\n"), self.note.stat().st_mtime
        after = [l.replace(old, new) if l == old else l for l in before]
        self.note.write_bytes("\n".join(after).encode("utf-8"))
        os.utime(self.note, (stamp + 40, stamp + 40))
        server.note_steps.remember(self.note.resolve(), stamp, before, after, self.note.stat().st_mtime)

    def read(self):
        return self.note.read_bytes().decode("utf-8")

    def save(self, text, stamp):
        return server.note_save(self.vault, self.cfg, "Notizen/Beispiel.md", text, stamp)["mtime"]

    def test_numbers_survive_saving(self):
        m = self.open("# Beispiel\n- [ ] Angebot schreiben\nText")
        self.step("- [ ] Angebot schreiben", "- [ ] Angebot schreiben 🆔 A-7")
        m = self.save("# Beispiel\nNeu davor\n- [ ] Angebot schreiben\nText", m)
        self.assertEqual(self.read(), "# Beispiel\nNeu davor\n- [ ] Angebot schreiben 🆔 A-7\nText")
        # the editor still shows the text without the number and saves again
        self.save("# Beispiel\nNeu davor\n- [ ] Angebot schreiben\nText und mehr", m)
        self.assertEqual(self.read(), "# Beispiel\nNeu davor\n- [ ] Angebot schreiben 🆔 A-7\nText und mehr")

    def test_edited_line_keeps_its_words_and_gets_the_number(self):
        m = self.open("- [ ] Angebot schreiben\n- [ ] Raum buchen")
        self.step("- [ ] Angebot schreiben", "- [ ] Angebot schreiben 🆔 A-7")
        self.step("- [ ] Raum buchen", "- [ ] Raum buchen 🆔 A-8")
        self.save("- [ ] Angebot heute schreiben\n- [ ] Raum buchen", m)
        self.assertEqual(self.read(), "- [ ] Angebot heute schreiben 🆔 A-7\n- [ ] Raum buchen 🆔 A-8")

    def test_deleted_line_does_not_come_back(self):
        m = self.open("- [ ] Angebot schreiben\nText")
        self.step("- [ ] Angebot schreiben", "- [ ] Angebot schreiben 🆔 A-7")
        self.save("Text", m)
        self.assertEqual(self.read(), "Text")

    def test_foreign_change_stays_a_conflict(self):
        m = self.open("- [ ] Angebot schreiben\nText")
        self.step("- [ ] Angebot schreiben", "- [ ] Angebot schreiben 🆔 A-7")
        foreign = self.read() + "\nvon einem anderen Gerät"
        self.note.write_bytes(foreign.encode("utf-8"))
        os.utime(self.note, (1_700_000_900, 1_700_000_900))
        with self.assertRaises(c.Conflict):
            self.save("- [ ] Angebot schreiben\nMein Text", m)
        self.assertEqual(self.read(), foreign)



class InterfaceSize(unittest.TestCase):
    """Strg + / Strg −: eine Einstellung, feste Stufen, nie außerhalb von 80 bis 150 %"""

    def setUp(self):
        self.app, self.calls = dict(server.APP_DEFAULTS), []
        for p in (mock.patch.object(server, "load_cfg", lambda: {"app": dict(self.app)}), mock.patch.object(server, "save_cfg_patch", self.app.update),
                  mock.patch.dict(server.HOOKS, {"zoom": lambda: self.calls.append(self.app["ui_zoom"])})):
            p.start()
            self.addCleanup(p.stop)

    def test_steps_and_limits(self):
        self.assertEqual([server.zoom_set("in") for _ in range(7)], [110, 120, 130, 140, 150, 150, 150])
        self.assertEqual(server.zoom_set("reset"), 100)
        self.assertEqual([server.zoom_set("out") for _ in range(3)], [90, 80, 80])
        self.assertEqual(server.zoom_set(125), 125)
        self.assertEqual(server.zoom_set(999), 150)
        self.assertEqual(self.calls[-1], 150)           # die Fenster folgen der gespeicherten Größe

    def test_nonsense_changes_nothing(self):
        for bad in ("groß", None, "", [], {}):
            with self.assertRaises(c.Conflict):
                server.zoom_set(bad)
        self.assertEqual((self.app["ui_zoom"], self.calls), (100, []))



class MoveWhileRead(unittest.TestCase):
    """Windows verschiebt keine Datei, die gerade gelesen wird, auch nicht von work/place selbst."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src, self.to = Path(tmp.name) / "Notiz.md", Path(tmp.name) / "Ziel"
        self.src.write_text("Inhalt", encoding="utf-8")

    def move(self, blocked):
        real, calls = os.rename, []

        def rename(a, b):
            calls.append(a)
            if len(calls) <= blocked:
                raise PermissionError(13, "in use")
            return real(a, b)
        with mock.patch.object(es.os, "rename", rename), mock.patch("time.sleep"):
            return es.verschieben(self.src, self.to)

    def test_short_block_is_waited_out(self):
        self.assertEqual(self.move(3).read_text(encoding="utf-8"), "Inhalt")
        self.assertFalse(self.src.exists())

    def test_file_held_open_stays_where_it_is(self):
        with self.assertRaisesRegex(c.Conflict, "in einem anderen Programm geöffnet"):
            self.move(10 ** 6)
        self.assertTrue(self.src.exists())
        self.assertEqual(list(self.to.iterdir()), [])


class ProtectedAndPhone(ProjectPlan):
    """2.35.0: rule files change only with consent, the hint knows its task, meetings spoken on the phone wait as suggestions."""
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(server, "ui_refresh_soon", lambda: None), mock.patch.object(server, "mobil_log", lambda t: self.log.append(t)), mock.patch.object(server, "push_msg", lambda *a, **k: None),
                  mock.patch.object(server, "log_protocol", lambda t: None)):
            p.start()
            self.addCleanup(p.stop)
        self.log = []

    def test_guard_names_only_files_that_steer(self):
        top = c.PATHS["cockpit"]
        for rel in ("CLAUDE.md", "claude.md", A + "/CLAUDE.md", "AGENTS.md", "Skills/brief/SKILL.md", ".claude/rules.md", top + "/Quellen.md", top + "/Kalender.md", top + "/Briefings/Protokoll Routinen.md"):
            self.assertTrue(filing.guard(rel), rel)
        for rel in ("Tage/2026-12-30.md", A + "/! Strategie.md", A + "/Dokumente/Quellen.md", top + "/Eigene Notiz.md", top + "/Briefings/Morgen.md", "Meine CLAUDE.md Ideen.md", ""):
            self.assertFalse(filing.guard(rel), rel)

    def test_note_path_with_hash(self):
        """„Protokoll ansehen“ im Papierkorb: Der Ordner heißt wie die gelöschte Aufgabe, auch mit „#“. Ein Verweis auf einen Abschnitt geht weiter."""
        rel = "System/Papierkorb/2027-01-01 10-00-00 Aufgabe gelöscht - Zahlen liefern #zusage/Protokoll.md"
        (self.v / rel).parent.mkdir(parents=True)
        (self.v / rel).write_text("Mit Raute", encoding="utf-8")
        self.assertEqual(server.note_read(self.v, rel)["text"], "Mit Raute")
        (self.v / "Abschnitte.md").write_text("Notiz", encoding="utf-8")
        for link in ("Abschnitte#Teil", "Abschnitte|Name", "Abschnitte.md#Teil"):
            self.assertEqual(server.note_read(self.v, link)["text"], "Notiz")

    def test_protected_file_needs_consent(self):
        self.notiz("CLAUDE.md", "# Regeln\n")
        f = self.v / "CLAUDE.md"
        r = server.note_read(self.v, "CLAUDE.md")
        self.assertTrue(r["guard"])
        for sure in (False, None, "true", 1):
            with self.assertRaises(c.Conflict):
                server.note_save(self.v, CFG, "CLAUDE.md", "# weg\n", r["mtime"], sure)
        for act in (lambda: server.file_rename(CFG, self.v, "CLAUDE.md", "Alt"), lambda: server.file_move(CFG, self.v, "CLAUDE.md", A)):
            with self.assertRaisesRegex(c.Conflict, "Geschützte Datei"):
                act()
        self.assertEqual(f.read_text(encoding="utf-8"), "# Regeln\n")
        server.note_save(self.v, CFG, "CLAUDE.md", "# Regeln\n\nNeu\n", r["mtime"], True)
        self.assertIn("Neu", f.read_text(encoding="utf-8"))

    def test_main_folders(self):
        for d in ("05 Ressourcen", "Controlling", "Privates", "Ressourcen alt", c.PATHS["inbox"], c.PATHS["projects"]):
            (self.v / d).mkdir(parents=True, exist_ok=True)
        usual = [c.PATHS["inbox"], c.PATHS["projects"], "05 Ressourcen", "Controlling"]
        self.assertEqual(filing.usual_folders(self.v, "Controlling"), usual)
        deep, top = c.PATHS["projects"] + "/Zebra/Tief", lambda: server.folder_level(CFG, self.v, "", True, True)["dirs"]
        (self.v / deep).mkdir(parents=True)
        with mock.patch.object(server.vorlagen, "shared_dir", lambda *a: "Controlling"):
            L = top()
            self.assertEqual(([d["rel"] for d in L], [d["rel"] for d in L if d.get("open")]), (usual, [c.PATHS["projects"]]))
            for rel, on in ((deep, True), ("Privates", True), ("Controlling", False)):
                server.file_mark(self.v, {"path": rel, "fav": on})
            self.assertEqual([d["rel"] for d in top()], usual[:3] + ["Privates", deep])             # taken out stays out
            for m in server.file_marks(self.v):
                server.file_mark(self.v, {"path": m["rel"], "fav": False})
            self.assertEqual(top(), [])
            (self.v / "06 Resources").mkdir()
            self.assertEqual([d["rel"] for d in top()], ["06 Resources"])                          # a usual folder that comes later gets its star too

    def test_hint_keeps_the_number_of_its_task(self):
        st = {"hint": {"k": "angebot:1", "t": "x", "date": "2026-12-30"}}
        with mock.patch.object(server, "state_update", lambda f: f(st) or st):
            for bad in ("", None, "a b", "<b>", "x" * 99):
                server.tageshinweis_set({"k": "angebot:1", "mode": "task", "tid": bad})
                self.assertNotIn("tid", st["hint"])
            server.tageshinweis_set({"k": "angebot:1", "mode": "task", "tid": "aufgabe-12ab"})
        self.assertEqual((st["hint"]["done"], st["hint"]["tid"]), ("task", "aufgabe-12ab"))

    def test_meeting_from_the_phone_waits_for_a_yes(self):
        log = self.v / "job.log"
        log.write_text('Eingeordnet.\nTERMIN: {"title": "Abstimmung", "date": "2027-01-12", "start": "10:00", "project": "Strategie", "people": ["Erika Musterfrau"]}\n'
                       'TERMIN: {"title": "Ohne Tag"}\nTERMIN: kaputt\n', encoding="utf-8")
        with mock.patch.object(server.workplace, "projects", lambda: [{"name": "Strategie"}]):
            server.phone_meetings({"log": str(log)}, {"pfad": "Tage/x.md"})                    # dictated on the PC: suggestions come another way
            self.assertFalse(workplace.kern_read(self.v, server.dictation.open_rows))
            server.phone_meetings({"log": str(log)}, {"pfad": "Tage/x.md", "handy": "1"})
        L = workplace.kern_read(self.v, server.dictation.open_rows)
        self.assertEqual([(x["kind"], x["data"]["title"], x["data"]["date"], x["data"]["project"]) for x in L], [("meeting", "Abstimmung", "2027-01-12", "Strategie")])
        self.assertFalse(workplace.kern_read(self.v, lambda k: k.rows("termin")))
        self.assertIn("Terminvorschlag: Abstimmung", self.log[0])

    def test_day_of_a_late_dictation(self):
        now = dt.datetime.now().astimezone()
        self.assertEqual(server.uw_spoken(now.isoformat()), "")
        self.assertEqual(server.uw_spoken((now - dt.timedelta(days=1)).isoformat()), (now - dt.timedelta(days=1)).strftime("%d.%m.%Y"))
        for bad in ("", None, "gestern", (now + dt.timedelta(days=2)).isoformat(), "2001-01-01T10:00:00Z"):
            self.assertEqual(server.uw_spoken(bad), "")
        self.assertIn("Gesprochen wurde das Diktat am 29.12.2026", mobil.handy_prompt("", [], "29.12.2026", True))
        self.assertNotIn("TERMIN:", mobil.handy_prompt("", []))


class ServerQueue(unittest.TestCase):
    def test_room_for_all_files_of_the_page(self):
        """With the default of 5, Windows refused single files at the start and the window stayed at „Lese den Vault …“."""
        self.assertGreaterEqual(server.Server.request_queue_size, 128)
        self.assertIn("srv = Server((", inspect.getsource(server.start_server))


class NewsSummary(unittest.TestCase):
    """Zusammenfassung der News auf „Heute“: nur belegte Themen, kein Lauf ohne neue Meldungen, nichts aus dem Vault an die KI."""
    DAY = dt.date(2026, 12, 28)

    def reports(self, n=3):
        return [{"id": "r%d" % i, "title": "Meldung %d" % i, "date": "2026-12-28T05:0%d" % i, "via": "Beispielblatt", "summary": "Anreißer %d" % i} for i in range(1, n + 1)]

    def test_only_topics_with_known_reports(self):
        L = self.reports()
        out = 'Gern.\nNEWS-THEMEN: [{"thema": "Wärme", "text": "Frist verschoben.", "meldungen": [1, 3, 3]}, {"thema": "Erfunden", "text": "Ohne Beleg.", "meldungen": []}, {"thema": "Fremd", "text": "x", "meldungen": [9, 0, -1, true, "2"]}, 7]'
        self.assertEqual(news_summary.parse(out, L), [{"name": "Wärme", "text": "Frist verschoben.", "reports": ["r1", "r3"]}])
        self.assertEqual(news_summary.parse("NEWS-THEMEN: []", L), [])
        for bad in ("", "Dazu kann ich nichts sagen.", "NEWS-THEMEN: [kaputt]", None):
            self.assertIsNone(news_summary.parse(bad, L))

    def test_days_and_new_reports(self):
        old = dict(self.reports(1)[0], id="alt", date="2026-12-23")
        edge = dict(old, id="rand", date="2026-12-24")
        future = dict(old, id="morgen", date="2026-12-29")
        self.assertEqual([n["id"] for n in news_summary.select([old, edge, future] + self.reports(2), self.DAY)], ["r2", "r1", "rand"])
        self.assertTrue(news_summary.nothing_new([old], self.DAY, None))
        self.assertFalse(news_summary.nothing_new([edge], self.DAY, None))
        self.assertTrue(news_summary.nothing_new(self.reports(), self.DAY, {"at": "2026-12-28T06:30"}))
        # eine ältere Meldung, die erst jetzt gelesen wurde, zählt als neu
        self.assertFalse(news_summary.nothing_new([dict(edge, first_seen="2026-12-28T07:00")], self.DAY, {"at": "2026-12-28T06:30"}))

    def test_view_points_to_reports(self):
        d = {"at": "2026-12-28T06:30", "from": "2026-12-24", "to": "2026-12-28", "topics": [{"name": "A", "text": "a", "reports": ["r2", "weg"]}, {"name": "B", "text": "b", "reports": ["weg"]}]}
        self.assertEqual(news_summary.view(d, self.reports(), self.DAY)["topics"], [{"name": "A", "text": "a", "src": [1]}])
        self.assertIsNone(news_summary.view(d, self.reports(), self.DAY + dt.timedelta(days=8)))
        self.assertIsNone(news_summary.view(d, [], self.DAY))
        self.assertIsNone(news_summary.view(None, self.reports(), self.DAY))

    def run_job(self, answer, status="done"):
        """Ein Lauf wie am Morgen, die KI antwortet mit answer. Liefert den Auftrag und die Datei."""
        sent = {}
        with tempfile.TemporaryDirectory() as tmp:
            f, log = Path(tmp) / "data" / "news-summary.json", Path(tmp) / "x.log"
            log.write_text(answer, encoding="utf-8")
            today = dt.date.today().isoformat()
            news = [dict(n, date=today) for n in self.reports()]

            def start(vault, key, label, prompt, extra=(), alone=False):
                sent.update(key=key, prompt=prompt, extra=extra, alone=alone)
                return {"status": status, "log": str(log), "label": label, "message": "", "key": key}
            q = {"kind": "routine", "payload": news_summary.NAME}
            with mock.patch.object(news_summary, "FILE", f), mock.patch.object(c, "start_claude_job", start), mock.patch.object(c, "find_claude", lambda: "claude"), \
                    mock.patch.dict(server._ui, {"data": {"newsAll": news}}), mock.patch.multiple(server, _queue=[q], _active=[], job_running=lambda: False, akt_log=lambda *a: sent.__setitem__("note", a[0]),
                    state_update=lambda fn: None, log_protocol=lambda t: None, load_cfg=lambda: {"vault_path": tmp, "app": {"user_name": "Alex Beispiel"}}, _watch=lambda *a: None, ui_refresh_soon=lambda: None):
                server._pump()
                if status == "done" and q.get("job"):
                    server.news_summary_done(q["job"], q)
                sent["file"] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
                sent["again"] = server.routine_leer(Path(tmp), news_summary.NAME)
        return sent

    def test_run_stores_topics_and_sends_only_reports(self):
        r = self.run_job('NEWS-THEMEN: [{"thema": "Wärme", "text": "Frist verschoben.", "meldungen": [2]}]')
        self.assertEqual(r["file"]["topics"], [{"name": "Wärme", "text": "Frist verschoben.", "reports": ["r2"]}])
        self.assertEqual(set(r["file"]), {"at", "from", "to", "topics"})
        self.assertTrue(r["alone"] and "WebSearch" in r["extra"][-1] and "Read" in r["extra"][-1])
        self.assertIn("Meldung 2 | Anreißer 2", r["prompt"])
        self.assertNotIn("{{", r["prompt"])
        self.assertNotIn("Alex Beispiel", r["prompt"])
        self.assertTrue(r["again"], "Ohne neue Meldung läuft die KI nicht noch einmal")

    def test_unreadable_answer_keeps_file(self):
        r = self.run_job("Das geht leider nicht.")
        self.assertIsNone(r["file"])
        self.assertIn("keine lesbare Antwort", r["note"])

    def test_waits_for_todays_reports(self):
        for busy, built, want in ((True, 200, False), (False, 50, False), (False, 200, True)):
            with mock.patch.dict(c._news, {"busy": busy, "src": {"a": {"t": 100}}}), mock.patch.dict(server._ui, {"data": {"newsAll": []}, "built": built}):
                self.assertEqual(server.news_ready(), want)


if __name__ == "__main__":
    unittest.main(verbosity=1)
