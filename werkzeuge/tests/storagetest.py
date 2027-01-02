"""The storage rule (from 2.4.0): every value stands in one field, every other view, document and export reads it from there.

    python werkzeuge/tests/storagetest.py            all cases
    python werkzeuge/tests/storagetest.py outputs    one case

outputs     changes every source once (projects, contacts, meetings, tasks, events, posts) and compares all outputs: the new value arrives everywhere, the old one is gone everywhere
one_field   looks for the new value in the whole database: it stands in one cell (the log keeps old states and does not count)
decided     every column of the project tables is either a source in SOURCES or listed below with its reason
documented  every source stands in docs/storage.md, every table is either a source there or listed here with its reason
one_way     what is written into a note or file never comes back into the database: people, meetings and tasks keep their values
one_way_out every place in the program that moves, renames or removes a file stands in MOVERS with its reason; a new one fails, and one that is gone has to leave the list
frozen      a sent offer, agreed rates and an issued invoice keep what they said when the source changes

Duplicate files are searched by controllingtest.js, because files only appear with the app running. All names are invented.
"""
import ast
import datetime as dt
import json
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aufgaben  # noqa: E402
import board  # noqa: E402
import contacts_import  # noqa: E402
import contracts  # noqa: E402
import controlling  # noqa: E402
import evidence as N  # noqa: E402
import invoices as I  # noqa: E402
import offer  # noqa: E402
import events_posts  # noqa: E402
import foresight_data  # noqa: E402
import source_list  # noqa: E402
import project_plan as P  # noqa: E402
import tasks  # noqa: E402
import tasks_note  # noqa: E402
from billingtest import SENDER, Case, day  # noqa: E402

PAGE, OFFER, PLAN, REPORT, CONTROL, INVOICE, SHEET = "page", "offer", "plan", "report", "controlling", "invoice", "timesheet"
CONTACTS, MEETINGS, FILE, HEAD, TODAY, LINE, PROMISES, BOARD = "contacts", "meetings", "file", "note head", "today", "note line", "promises", "board"
EVENTS, EVENT_NOTE, POSTS, POST_NOTE = "events", "event note", "posts", "post note"
FORESIGHT, SOURCE_NOTE = "foresight", "source note"
EMPTY = tempfile.mkdtemp(prefix="wp-storagetest-")          # Foresight also counts notes, here there are none
PROJECT_TABLES = ("project_plan", "work_package", "milestone", "goal", "indicator", "measurement", "log_entry", "evaluation", "strand", "contract", "rate", "contract_deadline", "criterion", "current_state",
                  "time_entry", "team_member", "evidence", "invoice", "invoice_line", "change_request", "baseline", "baseline_package", "document_version")


class World:
    """One project with something in every table, and all outputs that show it."""
    def __init__(self):
        w = self.w = Case()
        k, s = w.k, w.set
        s("project_plan", {"background": "Start", "client_budget_cents": 5000000})
        self.id = {"projekt": w.view()["project"]["id"], "organisation": k.find("Stadt Musterstadt", "organisation")[1]["id"], "person": k.find("Erika Musterfrau", "person")[1]["id"], "me": k.find("Alex Beispiel", "person")[1]["id"]}
        i = self.id
        s("project_plan", {"contact_id": "Erika Musterfrau"})
        i["contract"] = w.main(kind="time", bill_name="Stadt Musterstadt", bill_street="Rathausplatz 1", bill_postcode="12345", bill_city="Musterstadt")
        i["rate"] = s("rate", {"contract_id": i["contract"], "unit": "day", "cents": 80000})
        i["milestone"] = s("milestone", {"name": "Übergabe", "due_on": day(40)})
        i["strand"] = s("strand", {"name": "Aufbau"})
        i["work_package"] = s("work_package", {"name": "Analyse", "planned_days": 5, "milestone_id": i["milestone"], "responsible_id": "Alex Beispiel", "strand_id": i["strand"], "starts_on": day(1), "ends_on": day(20)})
        i["goal"] = s("goal", {"text": "Alle nutzen dieselben Daten"})
        i["indicator"] = s("indicator", {"goal_id": i["goal"], "name": "Anteil", "unit": "Prozent"})
        i["measurement"] = s("measurement", {"indicator_id": i["indicator"], "measured_on": day(0), "value": 3})
        i["log_entry"] = s("log_entry", {"kind": "decision", "text": "Beschluss"})
        i["evaluation"] = s("evaluation", {"kind": "final", "evaluated_on": day(0), "goal_answer": "Ja"})
        i["criterion"] = s("criterion", {"package_id": i["work_package"], "text": "Liste liegt vor"})
        i["contract_deadline"] = s("contract_deadline", {"contract_id": i["contract"], "name": "Abgabe", "due_on": day(12)})
        i["time_entry"] = w.book(i["work_package"], 60, activity="Termin vorbereitet")
        with k.lock, k._tx():
            i["current_state"] = P.set_state(k, i["projekt"], "Der Stand ist gut") and k.db.execute("SELECT id FROM current_state").fetchone()[0]
        i["evidence"] = N.save(k, {"name": "Haftpflicht", "kind": "insurance", "valid_until": day(15)})
        N.use(k, w.p, i["evidence"], i["contract"])
        i["invoice"] = I.create(k, w.p, i["contract"], "time", day(-5), day(5))

    def outputs(self):
        k, w = self.w.k, self.w
        v, pid = w.view(), self.id["projekt"]
        r = contracts.overview(k, P.view)
        r.update(billing=I.overview(k), proof=N.overview(k))
        for x in r["billing"]["invoices"]:
            x["files"] = {}
        r["board"] = controlling.dashboard(r, dict(controlling.DEFAULTS), dt.date.today().isoformat(), "", "", "")
        o = I.content(k, P._row(k, "invoice", {"id": self.id["invoice"]}), SENDER, "ENTWURF")
        text = lambda B: offer.plain(B)
        return {PAGE: json.dumps(v, ensure_ascii=False), OFFER: text(offer.blocks(offer.snapshot(v, SENDER, 1))), PLAN: P.markdown(k, pid, "[[x]]"), REPORT: P.report(k, w.p),
                CONTROL: json.dumps(r, ensure_ascii=False), INVOICE: text(I.blocks(o)), SHEET: text(offer.timesheet(v, day(-30), day(30), SENDER)[0])}

    def put(self, table, field, value):
        k, rid = self.w.k, self.id.get(table)
        if table in ("projekt", "organisation", "person"):
            return k.save(table, {field: value}, rid)
        if table == "team_member":
            return self.w.set("team_member", {"person_id": "Alex Beispiel", field: value})
        if table == "current_state":
            with k.lock, k._tx():
                return P.set_state(k, self.id["projekt"], value)
        if table == "evidence":
            return N.save(k, {field: value}, rid)
        if table == "time_entry":           # while it stands in a draft it cannot be changed
            I.drop(k, self.w.p, self.id["invoice"])
        if table == "invoice":
            return I.edit(k, self.w.p, rid, {field: value})
        return self.w.set(table, {field: value}, None if table == "project_plan" else rid)


class Everyday(World):
    """The same project with contacts, meetings, tasks, events and posts, and the pages, notes and files that show them."""
    def __init__(self):
        super().__init__()
        k, i = self.w.k, self.id
        k.save("organisation", {"kurz": "MUS", "ort": "Nordstadt", "adresse": "Marktplatz 7, 12345 Musterstadt"}, i["organisation"])
        i["kim"] = k.find("Kim Muster", "person")[1]["id"]
        i["employer"] = k.save("organisation", {"name": "Beispiel Verein", "art": "partner"})
        k.save("person", {"organisation": "Beispiel Verein", "funktion": "Vorstand", "telefon": "0100 100"}, i["kim"])
        k.save("projekt", {"beteiligte": ["Alex Beispiel", "Erika Musterfrau", "Kim Muster"], "notiz_pfad": "03 Projekte/Stadt Musterstadt/Datenplattform/! Datenplattform.md"}, i["projekt"])
        i["termin"] = k.save("termin", {"titel": "Abstimmung", "beginn": day(2) + "T10:00", "projekt": self.w.p, "teilnehmende": ["Kim Muster"]})
        i["aufgabe"] = tasks.save(k, {"text": "Unterlage schicken", "projekt_id": i["projekt"], "frist": day(3), "pfad": "01 Daily Notes/Notiz.md", "people": {"gets": [i["kim"]]}})
        i["event"] = events_posts.save(k, "event", {"title": "Fachtag", "starts_on": day(9), "status": "geplant"})
        i["post"] = events_posts.save(k, "post", {"title": "Rückblick", "text": "Entwurf", "images": [{"path": "Bilder/a.png", "alt": "Bild"}]})
        i["topic"] = foresight_data.save(k, "topic", {"name": "Hafenlogistik"})
        i["source"] = foresight_data.source_for(k, "Institut Muster")
        i["study"] = foresight_data.save(k, "study", {"title": "Hafenstudie", "source_id": i["source"]})
        i["finding"] = foresight_data.save(k, "finding", {"topic_id": i["topic"], "study_id": i["study"], "text": "Häfen planen digital", "value": 12, "measured": 2026, "unit": "%", "confirmed_on": day(0)})
        i["topic_event"] = foresight_data.save(k, "topic_event", {"topic_id": i["topic"], "happens_on": "2028", "text": "Förderung endet"})

    def outputs(self):
        k, i = self.w.k, self.id
        js = lambda x: json.dumps(x, ensure_ascii=False)
        now = lambda v: {f: x for f, x in v.items() if f != "alias"}          # a former name stays as another spelling, so that links in old notes still work
        every = lambda *types: js([now(k.view(t, r)) for t in types for r in k.rows(t)])
        files = {rel: k._text(fm and [l for l in fm if not l.startswith("aliases: ")], title, body) for rel, (_, fm, title, body) in k._want().items()}
        v, task = P.view(k, k.name_of("projekt", i["projekt"])), tasks.get(k, i["aufgabe"])
        return {CONTACTS: every("person", "organisation"), MEETINGS: every("termin"), FILE: js(files).replace("\\n", "\n"), HEAD: "\n".join(x for f, x in k.project_frontmatter(i["projekt"]).items() if f != "aliases"), PAGE: js(v), BOARD: js(board.view(k, v)["tasks"]),
                TODAY: js(tasks_note.cards(k, dt.date.today())), LINE: tasks_note.line_of(task), PROMISES: events_posts.promises_note(k),
                EVENTS: js(events_posts.rows(k, "event")), EVENT_NOTE: events_posts.events_note(k, ""), POSTS: js(events_posts.rows(k, "post")), POST_NOTE: events_posts.posts_note(k), SOURCE_NOTE: source_list.note_news(k, ""),
                FORESIGHT: js(foresight_data.view(k, EMPTY, {}, 2031))}

    def put(self, table, field, value):
        k, i = self.w.k, self.id
        if table == "person":
            return k.save("person", {field: value}, i["kim"])
        if table in ("organisation", "projekt", "termin"):
            return k.save(table, {field: value}, i[table])
        if table == "organisation_tag":
            return k.change_tags(i["organisation"], [value])
        if table == "zugehoerig":
            return k.save("person", {"funktion": value}, i["kim"])
        if table == "aufgabe":
            return tasks.save(k, {field: value}, i["aufgabe"])
        if table == "document":
            return k.moved("01 Daily Notes/Notiz.md", value)
        if table in ("topic", "source", "study", "finding", "topic_event"):
            return foresight_data.save(k, table, {field: value}, i[table])
        if table == "post_image":
            return events_posts.save(k, "post", {"images": [{"path": "Bilder/a.png", field: value}]}, i["post"])
        return events_posts.save(k, table, {field: value}, i[table])


def d(n):
    """A date as a source, and how pages and documents write it."""
    return day(n), offer.day(day(n))


M = "Kennwort-%s"           # a word that appears nowhere else
# what it is, table, field, outputs that have to show it. A number or date has its own value and the way each output writes it.
SOURCES = [
    ("Projektname", "projekt", "name", (PAGE, OFFER, PLAN, CONTROL, INVOICE, SHEET)),
    ("Name des Kunden", "organisation", "name", (PAGE, OFFER, PLAN, CONTROL, SHEET)),
    ("Name einer Person", "person", "name", (PAGE, OFFER, PLAN, SHEET)),
    ("Rolle im Projekt", "team_member", "role", (PAGE, OFFER, PLAN)),
    ("Ausgangslage", "project_plan", "background", (PAGE, OFFER, PLAN)),
    ("Ziel des Projekts", "project_plan", "objective", (PAGE, OFFER, PLAN, REPORT)),
    ("Nicht enthalten", "project_plan", "out_of_scope", (PAGE, OFFER, PLAN)),
    ("Beitrag des Kunden", "project_plan", "client_input", (PAGE, OFFER, PLAN)),
    ("Annahmen", "project_plan", "assumptions", (PAGE, OFFER, PLAN)),
    ("Erläuterung zum Projektbudget", "project_plan", "client_budget_note", (PAGE, PLAN, REPORT)),
    ("Arbeitspaket", "work_package", "name", (PAGE, OFFER, PLAN, REPORT, SHEET, INVOICE)),
    ("Beschreibung des Pakets", "work_package", "description", (PAGE, OFFER, PLAN)),
    ("Ergebnis des Pakets", "work_package", "result", (PAGE, OFFER, PLAN, REPORT)),
    ("Fertig, wenn", "work_package", "done_when", (PAGE, OFFER, PLAN)),
    ("Beitrag des Kunden zum Paket", "work_package", "client_input", (PAGE, OFFER, PLAN, REPORT)),
    ("Nicht im Paket enthalten", "work_package", "out_of_scope", (PAGE, OFFER, PLAN)),
    ("Personentage", "work_package", "planned_days", {None: 7.25, PAGE: "7.25", OFFER: "7,25", PLAN: "7,25"}),
    ("Beginn des Pakets", "work_package", "starts_on", {None: d(3)[0], PAGE: d(3)[0], OFFER: d(3)[1], PLAN: d(3)[1]}),
    ("Ende des Pakets", "work_package", "ends_on", {None: d(33)[0], PAGE: d(33)[0], OFFER: d(33)[1], PLAN: d(33)[1]}),
    ("Meilenstein", "milestone", "name", (PAGE, OFFER, PLAN, REPORT)),
    ("Termin des Meilensteins", "milestone", "due_on", {None: d(44)[0], PAGE: d(44)[0], OFFER: d(44)[1], PLAN: d(44)[1], REPORT: d(44)[1]}),
    ("Strang", "strand", "name", (PAGE, PLAN)),
    ("Ziel mit Messgröße", "goal", "text", (PAGE, PLAN, REPORT)),
    ("Messgröße", "indicator", "name", (PAGE, PLAN, REPORT)),
    ("Messwert", "measurement", "value", {None: 87.25, PAGE: "87.25", PLAN: "87,25", REPORT: "87,25"}),
    ("Logbuch", "log_entry", "text", (PAGE, PLAN, REPORT)),
    ("Auswertung", "evaluation", "goal_answer", (PAGE, PLAN, REPORT)),
    ("Kriterium", "criterion", "text", (PAGE,)),
    ("Stand", "current_state", "text", (PAGE,)),
    ("Bezeichnung des Auftrags", "contract", "name", (PAGE, CONTROL)),
    ("Auftragsnummer", "contract", "order_number", (PAGE, INVOICE, SHEET)),
    ("Förderkennzeichen", "contract", "funding_code", (PAGE,)),
    ("Rechnungsempfänger", "contract", "bill_name", (PAGE, INVOICE)),
    ("Straße des Rechnungsempfängers", "contract", "bill_street", (PAGE, INVOICE)),
    ("Leitweg-ID", "contract", "buyer_reference", (PAGE, INVOICE)),
    ("Vergabenummer", "contract", "tender_number", (PAGE,)),
    ("Umsatzsteuer", "contract", "vat_percent", {None: 7, OFFER: "Umsatzsteuer 7 %"}),
    ("Ende des Vertrags", "contract", "ends_on", {None: d(47)[0], PAGE: d(47)[0], CONTROL: d(47)[0]}),
    ("Frist", "contract_deadline", "name", (PAGE, CONTROL)),
    ("Tagessatz", "rate", "cents", {None: 81700, PAGE: "81700", OFFER: "817,00"}),
    ("Tätigkeit einer Buchung", "time_entry", "activity", (PAGE, SHEET)),
    ("Zeit einer Buchung", "time_entry", "minutes", {None: 435, PAGE: "435", SHEET: "7:15"}),
    ("Nachweis", "evidence", "name", (PAGE, CONTROL)),
    ("Hinweis auf der Rechnung", "invoice", "note", (PAGE, INVOICE)),
]
# The same for everything beside the projects, see Everyday.
EVERYDAY = [
    ("Name eines Kontakts", "person", "name", (CONTACTS, MEETINGS, FILE, HEAD, PAGE, TODAY, LINE, PROMISES)),
    ("Telefon einer Person", "person", "telefon", (CONTACTS, FILE)),
    ("E-Mail einer Person", "person", "email", {None: "kennwort@example.org", CONTACTS: "kennwort@example.org", FILE: "kennwort@example.org"}),
    ("Notiz zu einer Person", "person", "notiz", (CONTACTS, FILE)),
    ("Funktion bei einer Organisation", "zugehoerig", "funktion", (CONTACTS, FILE)),
    ("Name einer Organisation", "organisation", "name", (CONTACTS, FILE, HEAD, PAGE)),
    ("Kürzel einer Organisation", "organisation", "kurz", (CONTACTS, FILE)),
    ("Ort einer Organisation", "organisation", "ort", (CONTACTS, FILE)),
    ("Adresse einer Organisation", "organisation", "adresse", (CONTACTS, FILE)),
    ("Notiz zu einer Organisation", "organisation", "notiz", (CONTACTS, FILE)),
    ("Tag einer Organisation", "organisation_tag", "tag", {None: "kennworttag", CONTACTS: "kennworttag", FILE: "kennworttag"}),
    ("Wiedervorlage eines Kunden", "organisation", "wiedervorlage", {None: d(51)[0], CONTACTS: d(51)[0]}),
    ("Name des Projekts an Terminen und Aufgaben", "projekt", "name", (MEETINGS, FILE, PAGE, TODAY)),
    ("Titel eines Termins", "termin", "titel", (MEETINGS, FILE)),
    ("Beginn eines Termins", "termin", "beginn", {None: d(5)[0] + "T14:35", MEETINGS: d(5)[0] + "T14:35", FILE: d(5)[0] + "T14:35"}),
    ("Ort eines Termins", "termin", "ort", (MEETINGS, FILE)),
    ("Notiz zu einem Termin", "termin", "notiz", (MEETINGS, FILE)),
    ("Ich bringe ein", "termin", "mitbringen", (MEETINGS,)),
    ("Ich erwarte", "termin", "erwarten", (MEETINGS,)),
    ("Text einer Aufgabe", "aufgabe", "text", (TODAY, BOARD, LINE, PROMISES)),
    ("Frist einer Aufgabe", "aufgabe", "frist", {None: d(6)[0], TODAY: d(6)[0], BOARD: d(6)[0], LINE: "📅 " + d(6)[0], PROMISES: d(6)[1]}),
    ("Geplanter Tag einer Aufgabe", "aufgabe", "geplant", {None: d(4)[0], TODAY: d(4)[0], LINE: "⏳ " + d(4)[0]}),
    ("Ort der Notiz einer Aufgabe", "document", "path", (TODAY, BOARD, PROMISES)),
    ("Titel einer Veranstaltung", "event", "title", (EVENTS, EVENT_NOTE)),
    ("Ort einer Veranstaltung", "event", "place", (EVENTS, EVENT_NOTE)),
    ("Veranstalter", "event", "organizer", (EVENTS, EVENT_NOTE)),
    ("Notiz zu einer Veranstaltung", "event", "note", (EVENTS, EVENT_NOTE)),
    ("Titel eines Beitrags", "post", "title", (POSTS, POST_NOTE)),
    ("Text eines Beitrags", "post", "text", (POSTS, POST_NOTE)),
    ("Bildbeschreibung", "post_image", "alt", (POSTS, POST_NOTE)),
    ("Name eines Themas oder Unterthemas", "topic", "name", (FORESIGHT,)),
    ("Name einer Quelle", "source", "name", (FORESIGHT, SOURCE_NOTE)),
    ("Titel einer Studie", "study", "title", (FORESIGHT,)),
    ("Aussage einer Studie", "finding", "text", (FORESIGHT,)),
    ("Wert aus einer Studie", "finding", "value", {None: 61.25, FORESIGHT: "61.25"}),
    ("Ereignis zu einem Thema", "topic_event", "text", (FORESIGHT,)),
]
# Columns that are no source of a value of their own, with the reason
LINKS = "id document_id projekt_id package_id contract_id milestone_id strand_id goal_id indicator_id evidence_id person_id termin_id rate_id parent_id invoice_id invoice_line_id change_id baseline_id organisation_id responsible_id approved_by_id accepted_by_id " \
        "collected_by owner_id decided_by_id recipient_id contact_id client_id cancels_id " \
        "kunde_id ref_id post_id topic_id source_id study_id termin_id predecessor_id aufgabe_nr parent_nr log_id target_id".split()
TECH = "created changed deleted position board_position erstellt geaendert geloescht nr".split()
OWN = {     # shown on the project page only, or chosen from a list: one field, checked by the click tests of the pages
    "project_plan": "client_budget_cents", "work_package": "planned_is_estimate remaining_days expenses_cents optional status done_on approved_on kind billing price_cents priority progress_percent waiting_for",
    "milestone": "original_due_on reached_on payment_percent", "goal": "level target_group due_on accepted_on", "indicator": "unit baseline target source rhythm", "measurement": "measured_on source note",
    "log_entry": "number kind recorded_on priority status probability impact source shown ended_on", "strand": "note role status starts_on ends_on",
    "evaluation": "evaluated_on kind effect_answer economy_answer lasting_answer lessons_answer show_lessons period_from period_to",
    "contract": "kind legal_form step ordered_on starts_on cap_cents expenses_cents payment_days minutes_per_day rounding_minutes offer_number offer_date offer_valid_until offer_hide offer_template folder note bill_unit bill_postcode bill_city "
                "bill_email bill_vat_id vat_note tender_kind tender_url tender_note", "rate": "label unit valid_from valid_until fixed_on", "contract_deadline": "due_on due_time done_on note", "criterion": "aufgabe_nr done_on",
    "current_state": "stated_on source", "time_entry": "worked_on billable signed_on started_at ended_at", "team_member": "available_days internal_rate_cents level side starts_on ends_on",
    "evidence": "kind issued_on valid_until amount_cents note", "invoice": "number status issued_on due_on paid_on paid_cents period_from period_to file_path xml_path pdf_path sheet_path sent_on kind",
    "invoice_line": "text quantity unit price_cents vat_percent source share_percent own_text", "change_request": "number title reason status sent_on decided_on",
    "person": "status", "organisation": "art region website telefon email kundenstatus", "zugehoerig": "main starts_on ends_on", "alias": "name typ kind", "organisation_tag": "refused", "projekt": "phase paused",
    "termin": "ende kalender_id quelle entfallen kal_key frueher hinweise fuer", "meeting_project": "main", "teilnahme": "", "aufgabe": "status spalte priority erledigt", "task_person": "role",
    "event": "starts_on ends_on relation kind status link", "post": "status occasion topic format reason check_first", "post_image": "by_ai", "absence": "starts_on ends_on",
    "suggestion": "target_table payload text source_path source_place status", "change_item": "target_table field old_value new_value", "evidence_use": "required", "package_dependency": "kind lag_days",
    "goal_package": "", "package_meeting": "", "package_member": "", "picture_entry": "entry hidden", "document": "favorite color", "landmark": "key kind title weight checked mark other reason",
    "topic": "words research_words hidden", "source": "origin about website news_url news_kind calendar_url relation sells for_news for_events for_foresight for_clients for_overview",
    "study": "url kind grade published_on sample off", "finding": "client_group series unit measured need confirmed_on", "topic_study_off": "", "topic_event": "happens_on"}
NO_FACTS = {"meta": "Zähler und Versionsnummer der Datenbank", "protokoll": "frühere Stände für Rückgängig, wird nie als Quelle gelesen", "spiegel": "Prüfsummen der geschriebenen Dateien"}
FROZEN = {  # dated states that never change again
    "document_version": "kind number version issued_on valid_until total_cents content file_path status", "invoice": "snapshot xml", "baseline": "version reason fixed_on", "baseline_package": "name starts_on ends_on days cents optional",
    "forecast": "series year low middle high fixed_on"}


def _case(entry):
    """The new value, and how each output writes it."""
    what, table, field, where = entry
    if isinstance(where, dict):
        return where[None], {o: t for o, t in where.items() if o}
    word = "Kim Kennwort" if (table, field) == ("person", "name") else M % (table[:3] + field).replace("_", "").title()
    return word, {o: word for o in where}


def outputs(also_one_field=False):
    found = []
    for entry, world in [(x, World) for x in SOURCES] + [(x, Everyday) for x in EVERYDAY]:
        try:
            _one(entry, world, also_one_field)
        except Exception as ex:
            found.append(str(ex) if isinstance(ex, AssertionError) else "%s: %r" % (entry[0], ex))
    assert not found, "\n" + "\n".join(found)


def _one(entry, world, also_one_field):
    what, table, field, _ = entry
    w = world()
    new, want = _case(entry)
    before = w.outputs()
    for o, t in want.items():
        assert isinstance(new, (int, float)) or t not in before[o], "%s: „%s“ steht schon vorher in %s" % (what, t, o)
    w.put(table, field, new)
    after = w.outputs()
    for o, t in want.items():
        assert t in after[o], "%s (%s.%s) kommt in %s nicht an: %s" % (what, table, field, o, t)
    old, k = (OLD if world is World else OLD_EVERYDAY).get((table, field)), w.w.k
    for o, text in after.items():
        assert not old or old not in text, "%s: der alte Wert „%s“ steht noch in %s" % (what, old, o)
    if also_one_field and isinstance(new, str) and not new[:4].isdigit():
        cells = cells_with(k, new)
        assert cells == ["%s.%s" % (table, field)], "%s steht mehrfach in der Datenbank: %s" % (what, cells)


OLD = {("projekt", "name"): "Datenplattform", ("organisation", "name"): None, ("person", "name"): "Erika Musterfrau", ("work_package", "name"): "Analyse", ("milestone", "name"): "Übergabe", ("strand", "name"): "Aufbau",
       ("goal", "text"): "Alle nutzen dieselben Daten", ("log_entry", "text"): "Beschluss", ("criterion", "text"): "Liste liegt vor", ("contract_deadline", "name"): "Abgabe",
       ("time_entry", "activity"): "Termin vorbereitet", ("evidence", "name"): "Haftpflicht", ("contract", "bill_street"): "Rathausplatz 1"}


OLD_EVERYDAY = {("person", "name"): "Kim Muster", ("person", "telefon"): "0100 100", ("zugehoerig", "funktion"): "Vorstand", ("organisation", "kurz"): "MUS", ("organisation", "ort"): "Nordstadt", ("organisation", "adresse"): "Marktplatz 7",
                ("termin", "titel"): "Abstimmung", ("termin", "beginn"): day(2) + "T10:00", ("aufgabe", "text"): "Unterlage schicken", ("document", "path"): "Notiz.md", ("event", "title"): "Fachtag",
                ("post", "title"): "Rückblick", ("post", "text"): "Entwurf",
                ("topic", "name"): "Hafenlogistik", ("source", "name"): "Institut Muster", ("study", "title"): "Hafenstudie", ("finding", "text"): "Häfen planen digital", ("topic_event", "text"): "Förderung endet"}


def cells_with(k, text):
    """All columns of the database that hold this text. Left out: the log (old states for undo), the fingerprints of the exported files and the list of known spellings."""
    out = []
    for (t,) in k.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'").fetchall():
        if t in ("protokoll", "spiegel", "alias"):
            continue
        for c in [r[1] for r in k.db.execute("PRAGMA table_info(%s)" % t)]:
            n = k.db.execute("SELECT count(*) FROM %s WHERE CAST(%s AS TEXT) LIKE ?" % (t, c), ("%" + text + "%",)).fetchone()[0]
            out += ["%s.%s" % (t, c)] * n
    return out


def one_field():
    outputs(also_one_field=True)


def decided():
    k, known = Case().k, {}
    for _, t, f, _ in SOURCES + EVERYDAY:
        known.setdefault(t, set()).add(f)
    for more in (OWN, FROZEN):
        for t, f in more.items():
            double = known.setdefault(t, set()) & set(f.split())
            assert t not in NO_FACTS, "Zweimal eingeordnet: %s" % t
            assert not double, "Zweimal eingeordnet: %s %s" % (t, double)
            known[t] |= set(f.split())
    every = {r[0] for r in k.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'")}
    assert not set(PROJECT_TABLES) - every and not set(NO_FACTS) - every, "Tabelle gibt es nicht"
    assert not every - set(known) - set(NO_FACTS), "Neue Tabelle ohne Eintrag: %s" % ", ".join(sorted(every - set(known) - set(NO_FACTS)))
    for t in sorted(every - set(NO_FACTS)):
        have = {r[1] for r in k.db.execute("PRAGMA table_info(%s)" % t)}
        new = have - known.get(t, set()) - set(LINKS) - set(TECH)
        assert not new, "Neue Spalte in %s: %s. Ist es eine eigene Angabe? Dann gehört sie mit allen Ausgaben in SOURCES und docs/storage.md." % (t, ", ".join(sorted(new)))
        assert not known.get(t, set()) - have, "Spalte gibt es nicht: %s %s" % (t, known[t] - have)


def documented():
    text = (ROOT / "docs" / "storage.md").read_text(encoding="utf-8")
    missing = [what for what, t, f, _ in SOURCES + EVERYDAY if "| %s | `%s.%s` |" % (what, t, f) not in text]
    assert not missing, "Fehlt in docs/storage.md: %s" % ", ".join(missing)


def one_way():
    """Everything written out is changed by hand. The database keeps its values, except for the one free text a person may add below the hint."""
    w = Everyday()
    k, i = w.w.k, w.id
    with tempfile.TemporaryDirectory() as folder:
        vault = Path(folder)
        k.root = vault
        note = vault / "01 Daily Notes" / "Notiz.md"
        note.parent.mkdir(parents=True)
        note.write_text("# Notiz\n\n" + w.outputs()[LINE] + "\n", encoding="utf-8")
        k.mirror()
        before = {t: [dict(r) for r in k.db.execute("SELECT * FROM %s ORDER BY 1" % t)] for t in ("person", "organisation", "termin", "aufgabe", "task_person", "zugehoerig", "event", "post", "topic", "source", "study", "finding", "topic_event")}
        swap = (("Kim Muster", M % "Hand"), ("0100 100", "0999 999"), ("Vorstand", M % "Hand"), ("Abstimmung", M % "Hand"), ("Unterlage schicken", M % "Hand"), ("- [ ]", "- [x]"), (day(3), day(8)))
        files, changed = [note] + [p for d in ("Personen", "Organisationen", "Termine") for p in sorted((vault / d).rglob("*.md"))], 0
        for p in files:
            old = new = p.read_text(encoding="utf-8")
            for a, b in swap:
                new = new.replace(a, b)
            p.write_text(new, encoding="utf-8")
            changed += old != new
        assert len(files) >= 6 and changed >= 3, "Zu wenige Dateien zum Prüfen: %d, geändert %d" % (len(files), changed)
        said = [t["text"] for t in aufgaben.scan(vault, {"vault_path": folder})]
        assert len(said) == 1 and M % "Hand" in said[0], "Die geänderte Zeile wird nicht gelesen, der Vergleich sagt nichts: %s" % said
        aside = []
        k.mirror(lambda rel, label: aside.append(rel))          # the edited files go to the trash and are written again
        assert len(aside) == 2, "Geänderte Dateien nicht aufgehoben: %s" % aside
        # a new line, a copy of the task with another date and renamed files of a person and a client are only questions
        cfg, task = {"vault_path": folder}, before["aufgabe"][0]
        more = note.parent / "Von Hand.md"
        more.write_text("# Von Hand\n\n- [ ] %s 📅 %s\n- [ ] %s\n" % (M % "Neue Zeile", day(9), task["text"]), encoding="utf-8")
        for d in ("Personen", "Organisationen"):
            p = next(iter(sorted((vault / d).glob("*.md"))))
            p.rename(p.with_name(M % "Umbenannt" + ".md"))
        k.mirror(lambda rel, label: aside.append(rel))
        r = tasks_note.read(vault, cfg, k, quiet=0)
        assert not r["new"] and any(M % "Neue Zeile" in t["raw"] for t in r["asks"]), "Eine Zeile von außerhalb ist kein Vorschlag: %s" % r
        # an address book is only compared: a different value for a known person and an unknown person are questions, also when nothing is ticked
        card = "BEGIN:VCARD\nVERSION:3.0\nFN:%s\nTITLE:%s\nEND:VCARD\n"
        cards = contacts_import.parse((card % ("Kim Muster", M % "Adressbuch") + card % ("Lea Probe", M % "Adressbuch")).encode("utf-8"))
        found = contacts_import.look(k, cards)["items"]
        assert len(found) == 2, "Das Adressbuch wird nicht verglichen: %s" % found
        contacts_import.apply(k, cards, {})
        for t, L in before.items():
            now = [dict(r) for r in k.db.execute("SELECT * FROM %s ORDER BY 1" % t)]
            assert now == L, "%s wurde aus einer Datei geändert: %s" % (t, [(a, b) for a, b in zip(L, now) if a != b][:2] or (len(L), len(now)))
        # the one exception: text below the hint in an otherwise unchanged file
        for d, t, rid in (("Personen", "person", i["kim"]), ("Termine", "termin", i["termin"])):
            p = next(p for p in (vault / d).rglob("*.md") if rid in p.read_text(encoding="utf-8"))
            p.write_text(p.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + M % "Zusatz" + "\n", encoding="utf-8")
            k.adopt()
            assert k.get(t, rid)["notiz"] == M % "Zusatz", "Ergänzter Text aus %s kommt nicht an" % d


def frozen():
    w = World()
    k, p, i = w.w.k, w.w.p, w.id
    v = w.w.view()
    x = P.add_version(k, p, "offer", v["offer"]["number"], offer.snapshot(v, SENDER, 1), v["costs"]["net"])
    P.set_version_status(k, p, x, "accepted")
    said = P.version_content(k, p, x)
    number, o = w.w.issue(i["invoice"])
    w.put("projekt", "name", M % "Neu")
    w.w.k.save("organisation", {"name": M % "Kunde"}, i["organisation"])
    w.put("contract", "bill_name", M % "Empfänger")
    assert P.version_content(k, w.w.view()["project"]["name"], x) == said
    snapshot = P._row(k, "invoice", {"id": i["invoice"]})["snapshot"]
    assert json.loads(snapshot) == o and M % "" not in snapshot
    for sql in ("UPDATE rate SET cents = 1", "UPDATE invoice SET snapshot = ''", "UPDATE invoice_line SET price_cents = 1", "UPDATE baseline_package SET cents = 1"):
        try:
            k.db.execute(sql)
        except Exception as ex:
            assert "frozen" in str(ex), ex
        else:
            raise AssertionError("Ließ sich ändern: " + sql)


# A file of the vault changes its place only through filing.move (one file, links follow with file_moved) or workplace.trash_move (into the bin, can be undone).
# Whoever needs another place asks these two. This list may only get shorter: (file, function): how many calls and why it is none of the two.
VAULT_FILES = {
    ("einsortieren.py", "verschieben"): (3, "the one move itself: never overwrites, takes a copy back if the source is locked"),
    ("workplace.py", "_into_bin"): (3, "the way into the bin, behind trash_move"),
    ("workplace.py", "undo_moved"): (2, "the way back out of the bin"),
    ("workplace.py", "_drop_empty"): (1, "removes folders that are empty after a move"),
    ("workplace.py", "project_new"): (1, "takes back the folder it has just made when the database refuses the project"),
    ("neu.py", "trash_archive"): (1, "old entries of the bin go into its archive"),
    ("neu.py", "_trash_undo"): (1, "undo writes the earlier state through a temporary file, the place stays"),
    ("neu.py", "bulk"): (1, "writes changed notes through a temporary file, the place stays"),
    ("file_versions.py", "replace"): (2, "an earlier state comes back under the same name"),
    ("office.py", "_rewrite"): (1, "saves a changed document under the same name"),
    ("word_file.py", "write"): (2, "writes a document through a temporary file"),
    ("vorlagen.py", "pdf_export"): (2, "a new PDF gets its name"),
    ("server.py", "offer_act"): (1, "takes back the file it has just made when the database refuses the version"),
    ("server.py", "inbox_leere_ordner"): (1, "empty folders of the inbox go into the bin"),
    ("server.py", "person_forget"): (1, "a person is deleted for good: the page the database made goes as well"),
    ("server.py", "notes_from_db"): (1, "a file of ideas goes into the bin after it was taken over"),
    ("mobil.py", "move_done"): (1, "a parcel of the phone app is put aside after it was read"),
    ("kern.py", "_write"): (3, "pages made from the database, through a temporary file"),
    ("cockpit.py", "safe_replace"): (1, "writes a note through a temporary file, the place stays"),
}
OWN_FILES = {        # files of the program and its data folder, never a file of the vault
    ("app.py", "(module)"): 1, ("app.py", "set_autostart"): 2, ("app_mac.py", "set_autostart"): 1, ("cockpit.py", "backup"): 1, ("conversation.py", "meta_write"): 1, ("conversation.py", "remove"): 2,
    ("conversation.py", "to_mp3"): 3, ("conversation.py", "fetch"): 2, ("github_update.py", "cleanup"): 1, ("github_update.py", "download"): 1, ("mobil.py", "write_status"): 1, ("office.py", "_soffice_pdf"): 3,
    ("news_summary.py", "save"): 1, ("office.py", "preview_pdf"): 1, ("office.py", "_prune"): 1, ("office.py", "page_png"): 1, ("server.py", "save_cfg_patch"): 1, ("server.py", "state_update"): 1, ("server.py", "ki_token_remove"): 2,
    ("server.py", "dateien_fertig"): 1, ("server.py", "_backup_run"): 7, ("server.py", "backup_clean"): 1, ("server.py", "backup_aussortieren"): 1, ("server.py", "firmenlogo_set"): 1, ("server.py", "background_set"): 1, ("server.py", "uw_verschriften"): 1,
    ("server.py", "uw_beiseite"): 2, ("server.py", "Handler"): 2, ("server.py", "Recorder"): 1, ("server.py", "talk_ai_done"): 1, ("server.py", "dictation_done"): 1, ("social.py", "speichern"): 1, ("unterwegs.py", "Ablage"): 1, ("upgrade.py", "backup"): 1,
    ("vault_import.py", "apply"): 3, ("workplace.py", "kern_build"): 3,
}
NO_FILES = {("server.py", "talk_do"): 1}         # calls of the same name that touch no file


def movers():
    """{(file, function): how many calls} of everything that can move, rename, replace or remove a file."""
    out = {}

    def walk(node, name, at):
        for x in ast.iter_child_nodes(node):
            inner = at or (x.name if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else "")
            if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute):
                what, base = x.func.attr, getattr(x.func.value, "id", "")
                system = base in ("os", "shutil") and what in ("move", "rename", "renames", "replace", "remove", "unlink", "rmdir", "removedirs", "rmtree")
                path = base not in ("os", "shutil") and (what in ("unlink", "rename", "rmdir") or what == "replace" and len(x.args) == 1 and not x.keywords)
                if system or path or what == "safe_replace":
                    out[name, inner or "(module)"] = out.get((name, inner or "(module)"), 0) + 1
            walk(x, name, inner)
    for f in sorted(ROOT.glob("*.py")):
        walk(ast.parse(f.read_text(encoding="utf-8")), f.name, "")
    return out


def one_way_out():
    known = {**{x: n for x, (n, _) in VAULT_FILES.items()}, **OWN_FILES, **NO_FILES}
    found = movers()
    more = {x: n for x, n in found.items() if n > known.get(x, 0)}
    less = {x: n for x, n in known.items() if n > found.get(x, 0)}
    assert not more, "Neue Stelle, die Dateien verschiebt oder entfernt. Bitte filing.move oder workplace.trash_move benutzen: %s" % more
    assert not less, "Diese Stelle gibt es so nicht mehr, bitte die Liste kürzen: %s" % less


CASES = (outputs, one_field, decided, documented, one_way, one_way_out, frozen)
if __name__ == "__main__":
    bad = 0
    for f in CASES:
        if len(sys.argv) > 1 and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            print("ok      ", f.__name__)
        except Exception:
            bad += 1
            print("FEHLER  ", f.__name__)
            traceback.print_exc()
    print("%d Fälle, %d Fehler" % (len(CASES), bad))
    sys.exit(1 if bad else 0)
