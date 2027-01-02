"""Baut die Website workplace-app.de (Deutsch und Englisch) als statische Seiten nach website/site/.

Aufruf: python website/bauen.py [--live]

Quellen:
- Handbuch: Liste HB in web/cockpit.html (dieselben Texte wie in der App), englisch über web/i18n/en.js.
- Werbetexte, Download, Fragen: unten in diesem Skript (TXT).
- Bilder: website/bilder/<sprache>/ (nur aus dem Beispiel-Workplace, werkzeuge/workplace_demo.py).
- Filme: website/film/ (nicht im Repository, zu groß): werbung-de.mp4, werbung-de-hochkant.mp4, funktionen-de.mp4, dazu die Vorschaubilder.
  Ohne sie bricht --live ab. Der Erklärtext steht fest im Bild, deshalb keine .vtt-Datei mit denselben Sätzen dazulegen.
- Bilder, Filme, CSS und JS bekommen eine Kennung aus dem Inhalt (?v=…), damit Browser geänderte Dateien sofort laden.
Keine Fremdskripte, keine Cookies, keine eingebundenen Schriften von fremden Servern.
"""
import handbuch
import hashlib
import html
import json
import posixpath
import re
import recht
import installation
import second_brain
import seiten
import start
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
import sys
# „python website/bauen.py --live“ baut die Version zum Hochladen nach website/live/:
# ohne Entwurfsleiste, ohne noindex, mit robots.txt, sitemap.xml, .htaccess und festen Adressen.
LIVE = "--live" in sys.argv
SITE_URL = "https://www.workplace-app.de"
# Besucherstatistik (Umami Cloud), nur in der Live-Version. Wortlaut wie vom Inhaber vorgegeben.
# Nachweis für die Google Search Console (HTML-Tag), nur in der Live-Version.
GOOGLE_VERIFY = '<meta name="google-site-verification" content="LRNFDro3z9zocuukr6SOQCq9CYppJGQhnKdict6bRHc">'
UMAMI = '<script defer src="https://cloud.umami.is/script.js" data-website-id="9f22503e-0e3f-455f-b09e-c4e93bd7121e"></script>'
OUT = HERE / ("live" if LIVE else "site")
REPO_URL = "https://github.com/42cm/workplace"
DOWNLOAD_URL = REPO_URL + "/releases/latest/download/workplace-main.zip"      # feste Version, gebaut von .github/workflows/release.yml
VERSION = (REPO / "version.txt").read_text(encoding="utf-8").strip()
E = html.escape

# ---------------------------------------------------------------- Quellen aus der App
APP = (REPO / "web" / "cockpit.html").read_text(encoding="utf-8")


def _hb():
    a = APP.index("const HB = [")
    b = APP.index("];", APP.index("{id: \"tasten\"", a)) + 1
    js = APP[a + len("const HB = "):b]
    js = re.sub(r'([{,]\s*)(id|t|i|img|w|s|v|st|g|tag|gr|md|mn):\s', r'\1"\2": ', js)
    return json.loads(js)


def _pk():
    m = re.search(r"const PK = (\{.*?\});\n", APP)
    return json.loads(m.group(1))


def _en():
    s = (REPO / "web" / "i18n" / "en.js").read_text(encoding="utf-8")
    s = s[s.index("window.I18N.en = ") + 17:].rstrip().rstrip(";")
    s = re.sub(r"\\(.)", lambda m: m.group(0) if m.group(1) in '"\\/bfnrtu' else "\\" + m.group(0), s)  # JS erlaubt "\.", JSON nicht
    return json.loads(s)["full"]


def _grp():
    m = re.search(r"const HB_GRP = (\[.*?\]);\n", APP, re.S)
    return json.loads(m.group(1))


HB, PK, EN = _hb(), _pk(), _en()
HB_GRP = _grp()          # Reihenfolge und Überschriften des Handbuchs stehen in der App
HB_GROUPS = [(k, ids) for k, _, ids in HB_GRP]
# Texte, die das Wörterbuch der App (noch) nicht kennt
EN.update({
    "Ordner Papierkorb (im work/place unter System/Papierkorb, im bisherigen Vault unter Sicherungen/Cockpit-Papierkorb).":
        "Bin folder (in a work/place folder under System/Papierkorb, in an older vault under Sicherungen/Cockpit-Papierkorb).",
    "Ein Klick auf ein Projekt öffnet es im work/place.": "Clicking a project opens it in work/place.",
    "Funktionieren in jedem Programm.": "Work in every program.",
})


def tr(lang, s):
    if lang == "de" or not s:
        return s
    if s in EN:
        return EN[s]
    if s in EN_SITE:
        return EN_SITE[s]
    # Teilweise bekannt? Dann den deutschen Text lassen und in der Prüfung melden.
    MISSING.add(s[:90])
    return s


MISSING = set()

# Englisch für Handbuch-Texte, die in web/i18n/en.js noch fehlen (neue Kapitel der App)
EN_SITE = {
 "Projekte › Aufmerksamkeit": "Projects › Attention",
 "Die Liste der Projekte, die diese Woche haken. Je Projekt eine Zeile, Rot vor Gelb, mit dem nächsten Schritt als Knopf.":
  "The list of projects that are stuck this week. One row per project, red before yellow, with the next step as a button.",
 "work/place prüft jedes laufende Projekt auf fünf Signale: ein Termin in den nächsten sieben Tagen ist noch nicht vorbereitet, Aufgaben sind über der Frist, ein Angebot ist seit über zwei Wochen ohne Bewegung, seit über 30 Tagen gab es weder Notiz noch Gespräch, oder ein beauftragtes Projekt hat weder offene Aufgabe noch Termin.":
  "work/place checks every running project for five signals: a meeting in the next seven days is not yet prepared, tasks are overdue, an offer has not moved for over two weeks, there has been no note or conversation for over 30 days, or a commissioned project has neither an open task nor a meeting.",
 "Der Knopf rechts legt den nächsten Schritt als Aufgabe im Projekt an oder öffnet das Projekt. „Später“ blendet das Projekt zwei Wochen aus.":
  "The button on the right adds the next step as a task in the project or opens the project. “Later” hides the project for two weeks.",
 "Oben filtern die Phasen. Unten stehen eingeklappt die Projekte, die gerade ruhig laufen.":
  "The phases at the top filter the list. Below, collapsed, are the projects that are running smoothly.",
 "work/place liest nur. Eine Aufgabe entsteht erst, wenn du den Knopf drückst.":
  "work/place only reads. A task is only created when you press the button.",
}


# Piktogramme der Website: 3D-Bilder aus dem Set „Bunt 3D“ der App (Fluent Emoji, MIT), damit Website
# und Bilder neutral wirken. Die Bilder liegen in assets/img/3d/, die Zuordnung steht in site.css (.i-<name>).
PK3 = {"update": "import", "suche": "search", "board": "pin", "briefing": "t-kaffee", "claude": "spark", "diktat": "mic", "unterwegs": "talk", "dokumente": "doc", "e-mail": "mail",
       "einstellungen": "gear", "entscheidung": "flag", "frist": "hour", "geschafft": "check", "haken": "check",
       "heute": "sun", "idee": "bulb", "inbox": "inbox", "notizen": "note", "papierkorb": "trash", "personen": "group",
       "pfeil": "f-hybrid", "projekte": "folder", "punkte": "note", "radar": "radar", "schloss": "lock", "stift": "pen",
       "termin": "board", "wissensnetz": "link", "woche": "cal", "warnung": "bell", "spick": "note", "praesentation": "pres", "tasten": "f-online", "themen": "n-wirtschaft", "tage": "book", "events": "a-messe", "news": "news", "zusage": "t-handschlag", "look": "gear", "info": "info"}


def pk(name, cls="pk"):
    return '<span class="%s pk3 i-%s" aria-hidden="true"></span>' % (cls, PK3.get(name) and name or "info")


def pk3_css():
    return "".join(".i-%s{background-image:url(img/3d/%s.png)}" % (k, v) for k, v in PK3.items())


MARK_W = re.search(r'<path d="([^"]+)" fill="#3b5bdb" transform="([^"]+)"', (HERE / "assets/img/zeichen.svg").read_text()).groups()


def mark(cls="mk"):
    """Zeichen „Himmel-Feld“ zum Animieren (Feld, w, Strahlen)."""
    d, t = MARK_W
    return ('<svg class="%s" viewBox="0 0 100 100" aria-hidden="true"><defs><clipPath id="mkc"><rect x="10" y="10" width="80" height="80" rx="12"/></clipPath></defs>'
            '<rect width="100" height="100" rx="22" fill="#0f1b33"/><rect x="10" y="10" width="80" height="80" rx="12" fill="#e3ecff"/>'
            '<g clip-path="url(#mkc)"><rect class="fill" x="10" y="10" width="80" height="80" fill="#c9d7ff"/></g>'
            '<g class="w"><path d="%s" fill="#3b5bdb" transform="%s"/></g>'
            '<g class="rays" stroke="#ffd43b" stroke-width="6" stroke-linecap="round"><path d="M86 6l6-6M94 20h6M80 -2v-4"/></g></svg>' % (cls, d, t))


# ---------------------------------------------------------------- Seitenplan
PAGES = {  # Schlüssel: (Pfad de, Pfad en)
    "home": ("index.html", "en/index.html"),
    "features": ("funktionen.html", "en/features.html"),
    "brain": ("second-brain.html", "en/second-brain.html"),
    "download": ("download.html", "en/download.html"),
    "manual": ("handbuch/index.html", "en/manual/index.html"),
    "imprint": ("impressum.html", "en/imprint.html"),
    "privacy": ("datenschutz.html", "en/privacy.html"),
    "changes": ("neu.html", "en/changes.html"),
    "install": ("installation.html", "en/installation.html"),
    "data": ("daten.html", "en/data.html"),
    "contribute": ("mitmachen.html", "en/contribute.html"),
}
EXTRA = [  # Handbuch-Kapitel, die es in der App (noch) nicht als eigene Seite gibt
    {"id": "radar", "i": "radar", "img": "radar",
     "de": {"t": "Radar", "w": "Fünf feste Übersichten auf deine Arbeit: Beziehungen, Kunden, Markt und Themen, Umfeld und Social Media. Jede mit einem Bild und Hinweisen in Ampelfarben.",
            "s": ["Die Reiter Beziehungen, Kunden, Markt und Themen, Umfeld und Social Media zeigen je ein eigenes Bild. Darunter stehen Hinweise: Rot heißt handeln, Gelb im Blick behalten, Grün läuft gut. Rot steht oben.",
                  "Kunden: eine Matrix aus Gewicht (Projekte, Erwähnungen, Ansprechpersonen) und Wärme (letzter Kontakt). Oben links stehen wichtige Kunden, bei denen es still ist.",
                  "Markt und Themen: die Bewegung im Markt (News, Events) neben deiner Präsenz (Notizen, Projekte). Themen, bei denen sich der Markt bewegt und du kaum vorkommst, werden zum Hinweis.",
                  "Umfeld: Meldungen zu deinen Kunden mit dem letzten Kontakt daneben, dazu die Events der nächsten Wochen. Social Media: deine Themen der letzten 30 Tage neben den Beitrags-Ideen.",
                  "„Frag das Radar“ nimmt jede Frage an, gesprochen oder getippt. work/place zählt die Zahlen, die KI wählt das passende Bild (Matrix, Balken, Karte, Zeitlinie, Netz oder Tabelle) und schlägt drei Anschlussfragen vor.",
                  "Eine Auswertung lässt sich merken. Sie steht dann unter „Gemerkt“ und kann mit heutigen Zahlen neu berechnet werden. Filter wie Zeitraum oder „nur mit laufendem Projekt“ bleiben gespeichert."],
            "v": "Das Radar liest Daily Notes, Gesprächsnotizen, Projekte, Kontakte, News und Events. Es schreibt nichts in den Vault."},
     "en": {"t": "Radar", "w": "Five fixed views of your work: relationships, clients, market and topics, surroundings and social media. Each with a picture and hints in traffic-light colours.",
            "s": ["The tabs Relationships, Clients, Market and topics, Surroundings and Social media each show their own picture. Below are hints: red means act, yellow keep an eye on it, green is going well. Red comes first.",
                  "Clients: a matrix of weight (projects, mentions, contacts) and warmth (last contact). Top left are important clients who have gone quiet.",
                  "Market and topics: movement in the market (news, events) next to your presence (notes, projects). Topics where the market moves and you barely appear become a hint.",
                  "Surroundings: news about your clients with the last contact alongside, plus events in the coming weeks. Social media: your topics of the last 30 days next to the post ideas.",
                  "“Ask the radar” takes any question, spoken or typed. work/place counts the numbers, the AI picks the right chart (matrix, bars, map, timeline, network or table) and suggests three follow-up questions.",
                  "An analysis can be saved. It then sits under “Saved” and can be recalculated with today's numbers. Filters such as period or “only with a running project” are remembered."],
            "v": "The radar reads daily notes, conversation notes, projects, contacts, news and events. It writes nothing to the vault."}},
    {"id": "beitraege", "i": "stift", "img": "beitraege",
     "de": {"t": "Social Media", "w": "Beiträge aus deiner eigenen Arbeit schreiben und in beruflichen Netzwerken posten. work/place postet nie von selbst.",
            "s": ["Reiter Beiträge: Jeden Montag schlägt die KI bis zu drei Ideen aus deinen letzten zwei Wochen vor. „Eigener Beitrag“ startet mit einem leeren Text, den du auch einsprechen kannst.",
                  "„Posten …“ öffnet den Text zum Bearbeiten. Du wählst die Kanäle, work/place zählt die Zeichen je Kanal. Erst dein Klick veröffentlicht.",
                  "Bilder: Bis zu vier Bilder je Beitrag. Zu jedem Bild gehört eine kurze Bildbeschreibung für Menschen, die es nicht sehen. Du sprichst oder tippst sie, oder die KI schlägt nach einem Blick auf das Bild einen Text vor, den du prüfst.",
                  "Passt zu einer Idee ein vorhandenes Bild aus dem Projektordner, schlägt die KI es gleich mit vor. Bilder kopiert oder ändert sie nicht. Texte und Bilder liegen geordnet im Notizordner unter Social Media.",
                  "Reiter Netzwerk: Follower je Kanal, welche Beiträge gut ankamen und wer reagiert. Wer schon in deinen Kontakten steht, ist hervorgehoben.",
                  "Kanäle verbindest du unter Einstellungen › Social Media: Kanäle, mit Schritt-für-Schritt-Hinweisen.",
                  "Kunden und Personen kommen in Ideen nur vor, wenn die Information öffentlich ist."],
            "v": "Zugangsdaten liegen nur in deinem Datenordner. Jeder gepostete Beitrag steht im Protokoll."},
     "en": {"t": "Social media", "w": "Write posts from your own work and publish them in professional networks. work/place never posts on its own.",
            "s": ["Posts tab: every Monday the AI suggests up to three ideas from your last two weeks. “Own post” starts with an empty text, which you can also dictate.",
                  "“Post …” opens the text for editing. You choose the channels, work/place counts the characters per channel. Only your click publishes.",
                  "Images: up to four per post. Each image gets a short description for people who cannot see it. You dictate or type it, or the AI looks at the image and suggests a text for you to check.",
                  "If an existing image from the project folder fits an idea, the AI suggests it along with the idea. It never copies or changes images. Texts and images are filed in your notes folder under Social Media.",
                  "Network tab: followers per channel, which posts did well and who reacts. People already in your contacts are highlighted.",
                  "Connect channels under Settings › Social media: Channels, with step-by-step guidance.",
                  "Clients and people only appear in ideas if the information is public."],
            "v": "Access data stays in your data folder only. Every published post is logged."}},
]
HB_IMG = {"unterwegs": "handy", "dokfenster": "dokfenster", "praesentation": "praesentation", "aufm": "aufm", "pstat": "pstat", "kunden": "kontakte", "kimport": "kimport", "spick": "spick", "papierkorb": "papierkorb", "wp": "wp", "werk": "werk",
          "woche": "woche", "eingang": "eingang"}


# Ausnahme zur Neutral-Regel (Entscheidung des Inhabers 20.12.2026): work/place läuft nur mit Claude.
# Bei Voraussetzung und Einrichtung wird das klar gesagt. KEEP schützt diese Stellen vor neutral().
KEEP = "§CLAUDE§"
KEEP_OBS = "§OBSIDIAN§"   # nur auf den Seiten „Daten und Sicherheit“ (seiten.py) und „Second Brain“ (second_brain.py)
KEEP_CHAPTERS = {"ki", "st-claude"}


def keep(t):
    return t.replace("Claude", KEEP)


def chapters(lang):
    out = []
    for h in HB:
        img = HB_IMG.get(h["id"], h.get("img") or "")
        out.append({"id": h["id"], "i": h.get("i") or "info", "img": img, "t": tr(lang, h["t"]), "w": tr(lang, h["w"]),
                    "s": [tr(lang, x) for x in h.get("s") or []], "v": tr(lang, h.get("v") or ""), "st": h.get("st") or "",
                    "tag": [[u, tr(lang, t), tr(lang, w)] for u, t, w in h.get("tag") or []],
                    "g": [[tr(lang, t), i, tr(lang, w), im, [[tr(lang, x) for x in z] for z in L]] for t, i, w, im, L in h.get("g") or []]})
        if h.get("gr"):
            out[-1]["gr"] = {k: [[i, tr(lang, t), tr(lang, w)] for i, t, w in x] if k == "teile" else tr(lang, x) for k, x in h["gr"].items()}
        if h.get("md"):
            out[-1]["md"] = {k: x if k == "p" else tr(lang, x) for k, x in h["md"].items()}
        if h.get("mn"):
            out[-1]["mn"] = {"t": tr(lang, h["mn"]["t"]), "z": [tr(lang, z) for z in h["mn"]["z"]], "an": h["mn"]["z"].index("Nach Update suchen")}
        if h["id"] in KEEP_CHAPTERS:  # Einrichtung: hier bleibt der Name der KI stehen
            c = out[-1]
            for k in ("t", "w", "v"):
                c[k] = keep(c[k])
            c["s"] = [keep(x) for x in c["s"]]
    for x in EXTRA:
        out.append(dict(id=x["id"], i=x["i"], img=x["img"], **x[lang]))
    byid = {c["id"]: c for c in out}
    order = [i for _, ids in HB_GROUPS for i in ids if i in byid] + [c["id"] for c in out if not any(c["id"] in ids for _, ids in HB_GROUPS)]
    return [byid[i] for i in order]


ICON_ID = {"dateien": "projekte", "start": "entscheidung", "arbeitsweise": "schloss", "updates": "update", "vorbereitung": "termin", "einsprechen": "diktat", "talks": "personen", "suche": "suche", "netz": "wissensnetz",
           "st-allg": "einstellungen", "st-profil": "personen", "st-look": "look", "st-energie": "frist", "st-ordner": "projekte", "st-vorl": "dokumente", "st-sicher": "schloss",
           "st-handy": "unterwegs", "st-quellen": "news", "st-kanaele": "stift", "st-kal": "woche", "st-vorb": "briefing", "st-erin": "warnung", "st-spick": "spick",
           "st-claude": "claude", "st-leser": "personen", "st-ueber": "update", "st-dev": "tasten",
           "kimport": "personen", "playful": "idee", "zeitreise": "frist", "spiel": "idee", "projektweg": "termin", "projektplan": "board", "projektangebot": "dokumente", "projektbild": "wissensnetz", "contracts": "dokumente", "reporting": "frist", "billing": "dokumente", "st-controlling": "dokumente", "bilanz": "geschafft", "unterwegs": "unterwegs", "datenbank": "haken", "dokfenster": "dokumente", "praesentation": "praesentation", "mac": "einstellungen", "lernen": "idee", "aufm": "frist", "pstat": "projekte", "kmap": "personen", "tasten": "tasten", "themen": "themen", "tage": "tage", "spick": "spick"}  # Website-Piktogramm je Handbuch-Kapitel
ICON_FOR = {"spark": "claude", "sun": "heute", "inbox": "inbox", "pres": "projekte", "cal": "woche", "board": "board", "funnel": "entscheidung",
            "people": "personen", "book": "notizen", "heat": "radar", "ticket": "events", "news": "news", "note": "spick",
            "trash": "papierkorb", "gear": "einstellungen"}


def chap_icon(c):
    if c["id"] == "werk":
        return "dokumente"
    if c.get("id") in ICON_ID:
        return ICON_ID[c["id"]]
    return c["i"] if c["i"] in PK else ICON_FOR.get(c["i"], "info")


def hb_path(lang, cid):
    return ("handbuch/%s.html" if lang == "de" else "en/manual/%s.html") % cid


# ---------------------------------------------------------------- Texte
TXT = {
 "de": {
  "nav": [("features", "Funktionen"), ("brain", "Second Brain"), ("manual", "Handbuch"), ("install", "Installation")],
  "nav_proj": "Projekt", "nav_proj_items": [("contribute", "Mitmachen"), (REPO_URL + "/issues", "Fehler melden"), (REPO_URL, "Quellcode")],
  "nav_sub": "Untermenü %s", "nav_all": "Alle Kapitel im Überblick", "nav_film": "Film ansehen", "new_win": "öffnet in neuem Fenster", "m_all": "Alle Kapitel",
  "dl_btn": "Download", "lang_sel": "Sprache", "menu": "Menü", "skip": "Zum Inhalt springen",
  "draft": "Entwurf, noch nicht veröffentlicht",
  "foot_tag": "Die Desktop-App, die deinen Arbeitstag managt. Open Source.",
  "foot_cols": [("Produkt", [("features", "Funktionen"), ("brain", "Second Brain"), ("download", "Download"), ("changes", "Neuigkeiten"), ("home#filme", "Filme")]),
                ("Hilfe", [("manual", "Handbuch"), ("install", "Installation"), ("download#voraussetzungen", "Voraussetzungen"), ("data", "Daten und Sicherheit"), ("home#fragen", "Häufige Fragen")]),
                ("Projekt", [("contribute", "Mitmachen"), (REPO_URL, "Quellcode auf GitHub"), (REPO_URL + "/issues", "Fehler melden"), ("imprint", "Impressum"), ("privacy", "Datenschutz")])],
  "foot_note": "Alle Bildschirmfotos zeigen work/place mit erfundenen Beispieldaten.",
  "ch_h": "Neuigkeiten", "ch_title": "Neuigkeiten: was sich in work/place geändert hat",
  "ch_lead": "Jede neue Version von work/place, mit dem, was sich für dich ändert. Die Liste kommt direkt aus dem Quellcode und ist bei jedem Stand der Website aktuell.",
  "ch_ver": "Version", "ch_older": "Ältere Versionen anzeigen", "ch_note": "",
  "ch_all": "Alle früheren Versionen auf GitHub",
  "title_home": "work/place: vorbereitet in jeden Termin. Kostenlos für Windows und Mac",
  "desc": "Vorbereitet in jeden Termin, mit freiem Kopf. work/place ist eine kostenlose Open-Source-App für Windows und Mac: Sie bereitet mit KI deine Termine vor, behält Zusagen im Blick und sagt dir, woran du noch nicht gedacht hast.",
  "kicker": "Open Source für Windows und Mac", "kicker_v": "Version " + VERSION,
  "h1": "Dein Arbeitstag, <span>vorbereitet.</span>",
  "lead": "work/place liest deinen Obsidian-Vault und deinen Kalender. Zusammen mit Claude bereitet die App Termine vor, ordnet Diktate ein und zeigt jeden Morgen, was heute zählt. Entscheiden tust du.",
  "cta2": "Film ansehen",
  "facts": ["Kostenlos und quelloffen", "Windows und Mac (Vorschau)", "Deutsch und Englisch", "Läuft auf deinem Rechner"],
  "fl1": ("Daran hast du noch nicht gedacht", "Muster Logistik GmbH", "Seit fünf Wochen kein Kontakt, nächste Woche tagt der Vorstand."),
  "fl2": ("Vorschlag", "Region ergänzen?", "Probe Handel KG sitzt laut eigener Website in Musterland.", "Übernehmen", "Später"),
  "fl3": ("Als Nächstes", "06:45 Morgenbriefing · 10:30 Vorbereitung Abstimmung Datenplattform"),
  "status": [["hear", "Hört zu …"], ["think", "Claude bereitet den Termin um 10:30 vor"], ["prep", "Briefing für morgen entsteht"],
             ["done", "Gespeichert in der Daily Note"], ["aha", "Ein Hinweis wartet auf dich"]],
  "p_eyebrow": "Grundsätze", "p_h": "Eine App, die mitdenkt, und dir die Entscheidung lässt.",
  "p_lead": "work/place erledigt viel im Hintergrund. Drei Regeln gelten für jede Automatik.",
  "principles": [("Du siehst, was läuft.", "Oben rechts zeigt die Statusanzeige, was gerade arbeitet, was auf dein Ja wartet und was als Nächstes geplant ist."),
                 ("Erst Vorschlag, dann Speichern.", "Was work/place selbst herausfindet, erscheint als Vorschlag mit Quelle. Gespeichert wird nach deiner Zustimmung, per Knopf oder per Satz."),
                 ("Nichts geht verloren.", "Notizen und Dokumente löscht work/place nie. Was weg soll, landet im Papierkorb-Ordner, jede Änderung steht im Protokoll.")],
  "i_eyebrow": "Das steckt drin", "i_h": "Was work/place von sich aus tut.",
  "i_lead": "work/place verbindet Notizen, Kalender und Kontakte mit einem KI-Assistenten, der vorausdenkt. Eine Auswahl:",
  "inno": [("claude", "Sichtbare Automatik", "Die Statusanzeige erklärt jederzeit, was im Hintergrund passiert. Das Logo bewegt sich je nach Lage: zuhören, mitdenken, erledigt.", "„Läuft gerade: Sprachnotizen einordnen“"),
           ("diktat", "Sprache zuerst", "Ein Knopf auf jeder Seite nimmt alles auf: Notiz, Aufgabe, Termin oder Auftrag für ein Dokument. Die KI sortiert, du bestätigst mit einem Satz. Die Spracherkennung läuft auf deinem Rechner.", "„Alles übernehmen außer Probe Handel.“"),
           ("idee", "Daran hast du noch nicht gedacht", "Einmal am Tag ein Hinweis auf etwas, das untergehen könnte, etwa ein Kunde, der still geworden ist.", "„Seit fünf Wochen kein Kontakt.“"),
           ("termin", "Termine vorbereitet", "Vor jedem Termin stellt Claude Personen, offene Punkte und letzte Gespräche zusammen. Der Spickzettel liegt griffbereit.", "„Offen: Entscheidungsvorlage abstimmen“"),
           ("warnung", "Kunden-Frühwarnung", "Ein Punkt je Kunde zeigt Grün, Gelb oder Rot, aus letztem Kontakt, offenen Zusagen und nächstem Termin. Der Faden zeigt den Verlauf.", "„Rot: Zusage seit 12 Tagen offen“"),
           ("radar", "Akquise-Radar", "Ausschreibungen, Vergaben und Wechsel in Leitungen werden zu Vorschlägen. Dazu stehen Kontakte, die dir eine Tür öffnen können.", "„Wer kennt wen: Lea Kraus“"),
           ("frist", "Kapazitätswarnung", "Bleibt bis zu fälligen Zusagen kaum freie Zeit, schlägt work/place Schreibzeit in der größten Lücke vor. Erst dein Ja legt den Termin an.", "„Zwei Stunden am Donnerstag blocken?“"),
           ("notizen", "work/place lernt", "Sag „Merk dir: …“, und die Regel gilt ab sofort für jeden Auftrag an Claude. Sie steht lesbar in einer Notiz in deinem Vault.", "„Merk dir: Protokolle immer per E-Mail.“"),
           ("entscheidung", "Was hakt diese Woche?", "work/place prüft jedes laufende Projekt auf fünf Signale: Termin ohne Vorbereitung, Aufgaben über der Frist, Angebot ohne Antwort, lange Funkstille, kein nächster Schritt.", "„Onlineshop-Relaunch: Termin noch nicht vorbereitet“"),
           ("punkte", "Analyse auf Zuruf", "Stell dem Radar eine Frage. work/place zählt die passenden Zahlen, die KI wählt das Bild, das die Frage am klarsten beantwortet, und schlägt drei Anschlussfragen vor.", "„Welche Kunden haben seit dem Sommer kein Angebot bekommen?“")],
  "f_eyebrow": "Rundgang", "f_h": "Alles an einem Ort, der zu dir passt.",
  "feats": [("heute", "Heute", "Dein Tag auf einen Blick: Kalender links, Aufgaben für heute rechts, in der Mitte alles zum ausgewählten Punkt. Darunter Daily Notes, News und Events.",
             ["Ein Klick auf Termin, Aufgabe, Notiz, News oder Event zeigt Einzelheiten und passende Knöpfe", "Freie Zeit wird sichtbar und lässt sich verplanen", "Spickzettel für den nächsten Termin, immer im Vordergrund"]),
            ("wp", "Projekte als Schreibtisch", "Jedes Projekt hat einen eigenen Schreibtisch mit Aufgaben, Terminen, Zusagen, Dokumenten und den beteiligten Menschen.",
             ["Einsprechen, Aufgabe anlegen, Termin vorbereiten mit einem Klick", "„Was hakt diese Woche?“ und Projektstatus je Phase", "Aufträge an Claude direkt aus dem Projekt"]),
            ("woche", "Kalender mit Plan", "Eine oder vier Wochen als Zeitraster. Große Termine bekommen eingeplante Vorbereitungszeit, Lücken werden zu Vorschlägen.",
             ["Outlook- oder ICS-Kalender", "Monat, Jahr und Kalenderwoche immer im Blick", "Vorbereitung großer Termine im Blick", "Energiekurve des Tages"]),
            ("kontakte", "Kontakte mit Gedächtnis", "Jede Person steht einmal in der Datenbank und gehört zu so vielen Kunden und Organisationen, wie es passt. Frühere Arbeitgeber bleiben mit Zeitraum sichtbar. Dazu Projekte, Zusagen, Gespräche und Daily Notes. Die KI sucht fehlende Angaben auf öffentlichen Internetseiten und schlägt sie mit Quelle vor. Du übernimmst, änderst oder verwirfst.",
             ["Adressbuch aus der eigenen Cloud automatisch abgleichen oder per Datei übernehmen, ohne Doppelte", "Listen von A bis Z, mit Filter, Gruppen und Sortierung", "Vorschläge ab dem ersten Buchstaben", "Beliebig viele Personen einem Projekt zuordnen, auch per Sprache", "Doppelte Kunden, Organisationen und Personen erkennen und zusammenführen, mit Rückgängig", "Tags für Kunden und Organisationen selbst vergeben, Vorschläge aus deinen Notizen", "Landkarte: ein Klick auf ein Bundesland zeigt deine Organisationen dort"]),
            ("radar", "Radar mit fünf Blickwinkeln", "Beziehungen, Kunden, Markt und Themen, Umfeld und Social Media. Jede Übersicht zeigt ein Bild und darunter Hinweise in Ampelfarben: Rot handeln, Gelb im Blick behalten, Grün läuft gut.",
             ["„Frag das Radar“: jede Frage per Sprache, die KI wählt das passende Bild", "Kunden als Matrix aus Gewicht und Wärme", "Auswertungen merken und mit neuen Zahlen wiederholen"]),
            ("werk", "Dokumente mit Claude", "Präsentationen, Konzepte, Angebote und Protokolle. Du sagst, was entstehen soll, work/place sammelt die passenden Notizen und Vorlagen.",
             ["Auftrag einfach diktieren, auch oben in der Kopfzeile", "Eigene Vorlagen und die des Kunden", "Ergebnis als neue Datei, auf Wunsch als PDF"])],
  "film_eyebrow": "Filme", "film_h": "work/place in Bewegung.",
  "film_lead": "Zwei kurze Filme zeigen die App: einer gibt den Überblick, einer erklärt die Funktionen Schritt für Schritt.",
  "films": [("work/place im Überblick", "Ein Tag mit work/place: was es für dich vorbereitet und wie es sich anfühlt. Mit Text im Bild, ohne Ton."),
            ("Die Funktionen erklärt", "Von Heute über Inbox, Projekte und Editor bis zur Zeitreise. Der Text steht im Bild, einen Ton gibt es nicht.")],
  "film_soon": "Film folgt", "film_len": "Länge",
  "priv_eyebrow": "Deine Daten", "priv_h": "Deine Notizen bleiben bei dir.",
  "priv": [("schloss", "Läuft lokal", "work/place läuft auf deinem Rechner unter 127.0.0.1. Es gibt kein Konto und keinen Server von work/place."),
           ("notizen", "Markdown bleibt Markdown", "Alles steht weiter als lesbare Datei in deinem Obsidian-Vault. Du kannst work/place jederzeit weglassen."),
           ("papierkorb", "Keine Notiz geht verloren", "Nach jedem Löschen steht „Rückgängig“ in der Meldung. Vor jeder Änderung liegt eine Kopie im Papierkorb-Ordner, ein Protokoll hält fest, was geändert wurde."),
           ("pfeil", "Klare Verbindungen", "Ins Internet gehen nur die Abrufe, die du einrichtest, die Suche nach Updates und Claude, wenn du es angemeldet hast. Claude liest nur, was der Auftrag braucht.")],
  "os_eyebrow": "Open Source", "os_h": "Kostenlos. Quelloffen. Zum Mitmachen.",
  "os_lead": "work/place ist frei auf GitHub verfügbar. Du kannst den Code lesen, anpassen und Verbesserungen vorschlagen.",
  "os_btn": "Quellcode ansehen",
  "faq_h": "Häufige Fragen",
  "faq": [("Gibt es Support?", "Nein. "+recht.KURZ["de"].replace("„Rechtliche Hinweise“", "„Rechtliche Hinweise“ im Impressum")),
          ("Warum sind die Hinweise am Anfang noch dünn?", "work/place lernt aus dem, was du sammelst: Notizen, Gespräche, Kontakte, Termine und Anweisungen. Am ersten Tag ist das wenig, nach einigen Wochen schon viel mehr. Wer vorhandene Notizen übernimmt und nach Terminen kurz einspricht, merkt den Unterschied schneller."),
          ("Was kostet work/place?", "Nichts. work/place ist Open Source. Für die KI-Funktionen brauchst du ein bezahltes §CLAUDE§-Abo (Pro oder höher); dessen Kosten richten sich nach dem Angebot von Anthropic."),
          ("Welche KI brauche ich?", "work/place arbeitet mit §CLAUDE§ von Anthropic. Nötig ist ein bezahltes §CLAUDE§-Abo (Pro oder höher). Andere Anbieter sind noch nicht eingebaut. Der Code ist offen, Erweiterungen über GitHub sind willkommen."),
          ("Geht es auch ohne Claude?", "Ja. Ohne Claude zeigt work/place weiter Termine, Aufgaben, Notizen, Kontakte und Analysen. Vorbereitungen, Briefings und Dokumente brauchen Claude."),
          ("Wie lange dauert die Einrichtung?", "Meist einige Minuten. Installieren.cmd richtet alles ein, danach führt dich ein Assistent durch Notizordner, Profil, Claude, Darstellung, Kalender und Sicherung."),
          ("Kann ich work/place erst ausprobieren?", "Ja. Beim ersten Start legt work/place auf Wunsch ein Beispiel mit einem erfundenen Beratungshaus an. Ein Rundgang zeigt in acht Stationen Tag, Terminvorbereitung, Einsprechen, Inbox, Projekte, Aufgaben und Radar. KI, Kalender und eigene Notizen sind dafür nicht nötig."),
          ("Muss ich Obsidian schon kennen?", "Nein. Hast du noch keinen Vault, legst du in Obsidian einen leeren an. Der Einrichtungsassistent baut die nötigen Ordner und Vorlagen."),
          ("Läuft work/place auf dem Mac?", "Ja, als Vorschau ab macOS 12. Hauptfenster, Spickzettel, Symbol in der Menüleiste, Tastenkürzel, Kalender und Diktat laufen wie unter Windows. Mitteilungen haben auf dem Mac keine Knöpfe. Geprüft wird die Mac-Version bisher automatisch, die Bedienung auf einem echten Mac noch nicht von Hand. Für Linux gibt es keine Version."),
          ("Werden meine Notizen hochgeladen?", "Nein. work/place schickt deine Notizen an keinen eigenen Dienst. Claude liest nur die Inhalte, die ein Auftrag braucht, und nur wenn du Claude angemeldet hast."),
          ("Wie bediene ich work/place am liebsten?", "Mit der Stimme. Jede Seite hat einen Einsprechen-Knopf, Diktate werden lokal erkannt. Maus und Tastatur funktionieren genauso.")],
  "end_h": "Bereit für einen vorbereiteten Tag?", "end_p": "Herunterladen, Installieren.cmd starten, der Assistent erledigt den Rest.",
  # Funktionen-Seite
  "title_features": "Funktionen", "fx_h": "Alle Funktionen im Überblick",
  "fx_lead": "work/place ordnet deinen Arbeitstag in Bereiche. Jeder Bereich hat im Handbuch eine eigene Seite.",
  "fx_auto_h": "Was im Hintergrund läuft", "fx_auto_p": "work/place erledigt vieles von selbst, während du arbeitest. Hier steht in sieben Schritten, was das ist und wann du gefragt wirst. Ein Klick auf eine Zeile zeigt die Einzelheiten.",
  "day_h": "Ein normaler Tag", "each": "Jede Einstellung einzeln", "good": "Gut zu wissen",
  "aw_eyebrow": "Arbeitsweise", "aw_md_h": "Was sind Markdown-Dateien?", "aw_md_p": "Einfache Textdateien mit der Endung .md. Wenige Zeichen sorgen für die Gestaltung. Jeder Texteditor kann sie öffnen, auch in vielen Jahren noch.",
  "aw_fragen": [("Wo liegen meine Notizen?", "In einem gewöhnlichen Ordner auf deinem Rechner.", "Du kannst den Ordner jederzeit im Dateimanager öffnen, kopieren und sichern. Es gibt kein Konto und keinen Server von work/place."),
                ("Was macht die KI?", "Sie liest, was ein Auftrag braucht, und schreibt einen Entwurf.", "Zum Beispiel eine Terminvorbereitung, ein Briefing oder ein Dokument. Dafür gehen der Auftrag und die dafür gelesenen Notizen verschlüsselt an den Anbieter der KI. Die Antwort kommt auf deinen Rechner zurück."),
                ("Was läuft ohne KI?", "Suchen, zählen, erinnern, ordnen und Gesprochenes aufschreiben.", "Das alles geschieht auf deinem Rechner. Auch die Spracherkennung läuft dort."),
                ("Wer entscheidet?", "Du. Vorschläge gelten erst nach deinem Ja.", "Die KI löscht nichts, verschickt nichts und postet nichts. Vor jeder Änderung an einer Notiz liegt eine Kopie im Papierkorb."),
                ("Und wenn ich aufhöre?", "Alle Notizen bleiben lesbar.", "Es sind normale Textdateien. Du brauchst dafür kein bestimmtes Programm.")],
  "aw_data": "Daten und Sicherheit im Einzelnen", "aw_more": "Mehr dazu im Handbuch", "up_h": "Aktualisieren mit einem Rechtsklick.", "up_dl": "Zum Download",
  "fx_areas_h": "Die Bereiche der App", "fx_more": "Im Handbuch lesen",
  "fx_film": "Film: Die Funktionen erklärt",
  "sign_eyebrow": "Das Zeichen", "sign_h": "Ein Mensch am Tisch, von oben gesehen.",
  "sign_p": "Im w des Zeichens sitzt der Mensch an seinem Arbeitsplatz: Das gelbe Trapez in der Mitte ist der Kopf, die Striche links und rechts sind die Arme, der Rahmen ist der Tisch.",
  "sign_p2": "Der Kopf zeigt, was work/place gerade tut. Seine Farbe wechselt mit dem Zustand der App, in der Taskleiste genauso wie im Fenster. So siehst du auf einen Blick, ob die App zuhört, arbeitet oder etwas für dich hat.",
  "sign_states": ["Bereit", "Hört zu", "KI arbeitet", "Bereitet vor", "Gespeichert", "Neuer Hinweis", "Aha-Moment", "Diktat vom Handy", "Pause", "Ohne Verbindung"],
  "fx_other_h": "Außerdem", "fx_other": [("Zweisprachig", "Deutsch und Englisch, wählbar im Assistenten oder in den Einstellungen. Claude antwortet in der gewählten Sprache."),
                                           ("Dein Hintergrund", "Neun Bilder oder ein eigenes Foto, darüber Flächen wie aus Glas. Wie klar das Glas ist, hell oder dunkel und welche Symbole du siehst, wählst du selbst."),
                                           ("Größe nach Wunsch", "Schrift, Knöpfe und Bilder zusammen größer oder kleiner stellen, von 80 bis 150 %: mit Strg und + oder −, mit dem Mausrad oder per Regler. Die Größe bleibt gespeichert."),
                                           ("Handy-App", "Einsprechen, dein Tag, Termine, Projekte, Kunden, News und Events auf dem Handy, Ende-zu-Ende verschlüsselt über deine eigene Webadresse. Einmal koppeln, danach entsperrst du mit Gesichtserkennung oder Fingerabdruck."),
                                           ("Schnell gefunden", "Eine Nummer wie A-12 oder P-3 im Suchfeld öffnet die Aufgabe oder das Projekt. Das Handbuch hat ein eigenes Suchfeld."),
                                           ("Mit der Tastatur bedienbar", "Dialoge und Menüs lassen sich ohne Maus bedienen. Der gewählte Knopf ist deutlich markiert."),
                                           ("Eine Datenbank für alles", "Aufgaben, Zusagen, Termine, Projekte, Personen und Organisationen haben je eine feste Nummer. Was du auf einer Seite änderst, steht sofort auf allen anderen. Neue Aufgaben aus Notizen kommen von selbst dazu. Für Aufgaben ohne Projekt schlägt work/place das passende vor, mögliche Doppelte legst du mit einem Klick zusammen. Ein Termin behält Projekt, Teilnehmende und Notiz auch nach dem Verschieben. Jeden Tag prüft work/place, ob alles zusammenpasst, und bietet Reparaturen per Klick an."),
                                           ("Sicherung", "ZIP deines Vaults nach Zeitplan in einen Ordner deiner Wahl. Alte Sicherungen löscht work/place auf Wunsch nach deinen Fristen oder einer Obergrenze in Gigabyte, die jüngsten bleiben immer.")],
  # Download
  "title_download": "Download", "d_h": "work/place herunterladen",
  "d_lead": "Kostenlos, ohne Konto, für Windows und Mac (Vorschau). Die Installation richtet alles Nötige ein und startet den Einrichtungsassistenten.",
  "d_btn": "ZIP von GitHub laden", "d_ver": "Aktuelle Version " + VERSION,
  "d_steps_h": "Windows in vier Schritten",
  "d_steps": [("ZIP laden und entpacken", "Zum Beispiel nach <code>Dokumente\\Workplace</code>."),
              ("Installieren.cmd doppelklicken", "Windows fragt eventuell nach, ob die Datei ausgeführt werden darf. Danach zeigt ein Installationsfenster den Fortschritt."),
              ("Kurz warten", "Das Fenster sucht Python, richtet eine eigene Umgebung ein, legt Verknüpfungen an und startet die App. Beim ersten Mal dauert das einige Minuten."),
              ("Einrichtungsassistent folgen", "Sprache und Notizordner wählen, danach Profil, Claude, Darstellung, Kalender, News und Sicherung. Fast alles lässt sich überspringen, bestehende Dateien werden nie überschrieben.")],
  "d_mac_h": "Mac (Vorschau) in vier Schritten",
  "d_mac": [("Python installieren", "Python 3.10 bis 3.13 von python.org oder mit Homebrew, macOS 12 oder neuer."),
            ("Dasselbe ZIP laden und entpacken", "Es gibt keinen eigenen Mac-Download."),
            ("„Installieren (Mac).command“ öffnen", "Per Rechtsklick › Öffnen, oder im Terminal <code>sh install.sh</code>. work/place legt sich in deinen Programme-Ordner."),
            ("Freigaben erteilen", "Beim ersten Diktat fragt macOS nach dem Mikrofon. Für die Tastenkürzel ⌃⌥ Leertaste, N, C und H unter Systemeinstellungen › Datenschutz & Sicherheit › Bedienungshilfen freigeben.")],
  "d_inst": "Zum ersten Mal? Anleitung mit jedem Klick",
  "d_terms_h": "Kostenlos, ohne Support und ohne Gewähr",
  "d_terms_more": "Rechtliche Hinweise lesen",
  "d_mac_note": "Die Mac-Version ist eine Vorschau: Installation, Start und Spickzettel werden automatisch geprüft, die Bedienung auf einem echten Mac noch nicht von Hand. Rückmeldungen gern über GitHub.",
  "d_req_h": "Voraussetzungen",
  "d_req": [("Windows 10 oder 11 oder macOS 12", "Der Mac ist eine Vorschau."), ("Python 3.10 bis 3.13", "Windows: Fehlt es, bietet die Installation an, Python 3.12 mit winget zu installieren. Mac: von python.org oder mit Homebrew."),
            ("Obsidian mit einem Vault", "Ein leerer Vault genügt."), ("§CLAUDE§-Abo für die KI", "Bezahltes Abo (Pro, Max, Team oder Enterprise) oder Console-Konto mit Guthaben. Das kostenlose Konto reicht nicht. Das nötige Programm §CLAUDE§ Code installiert der Einrichtungsassistent mit einem Klick, danach meldest du dich einmal im Browser an. Ohne KI laufen Termine, Aufgaben und Notizen trotzdem."),
            ("Optional: Kalender-Link", "Ein veröffentlichter Outlook-Kalender oder ein ICS-Link."), ("Rund 1 GB freier Platz", "Die Spracherkennung lädt beim ersten Diktat ein Modell von etwa 500 MB.")],
  "d_where_h": "Wo deine Daten liegen",
  "d_where": [("Programm (Windows)", "<code>%LOCALAPPDATA%\\Programs\\Workplace</code>"), ("Daten (Windows): Einstellungen, Profilbild, Sicherungen, Protokolle", "<code>%LOCALAPPDATA%\\Workplace</code>"), ("Programm (Mac)", "<code>~/Applications/Workplace.app</code>"), ("Daten (Mac)", "<code>~/Library/Application Support/Workplace</code>"), ("Deine Notizen", "in deinem Obsidian-Vault, wie bisher")],
  "d_upd_h": "Aktualisieren und entfernen",
  "d_upd": "Rechter Mausklick auf das Symbol von work/place neben der Uhr (Mac: in der Menüleiste), dann „Nach Update suchen“. work/place holt die neue Version von GitHub. Gibt es eine, sagt es dir von selbst Bescheid. Von Hand geht es auch: neue Version herunterladen, entpacken und wieder <code>Installieren.cmd</code> starten (Mac: <code>install.sh</code>). Ersetzt wird nur das Programm, deine Einstellungen und Daten bleiben. <code>Deinstallieren.cmd</code> entfernt Programm und Verknüpfungen; deine Daten bleiben, außer du stimmst ausdrücklich zu.",
  "d_cc": "Du nutzt Claude Code? Dann kannst du Claude bitten, das Repository zu holen und <code>Installieren.cmd</code> auszuführen. Nur die Frage nach Python und den Zugriff auf das Repository bestätigst du selbst.",
  # Handbuch
  "title_manual": "Handbuch", "m_h": "Handbuch", "m_lead": "Dieselben Texte wie im Handbuch der App, mit Bildschirmfotos. In der App öffnest du es über die Seitenleiste oder das „?“ oben rechts.",
  "how": "So geht’s", "vault": "Im Vault", "rule": "Grundregel: work/place löscht keine Notizen und Dokumente. Vor jeder Änderung liegt eine Kopie im Papierkorb.",
  "prev": "Zurück", "next": "Weiter", "shot_cap": "Bildschirmfoto mit Beispieldaten", "all_ch": "Alle Kapitel",
  # Recht
  "title_imprint": "Impressum", "title_privacy": "Datenschutz",
  "imprint_body": "<p class='note'>Platzhalter. Die Angaben nach § 5 DDG (Name, Anschrift, Kontakt) werden vor der Veröffentlichung ergänzt.</p>",
  "privacy_body": ("<p class='note'>Entwurf. Vor der Veröffentlichung prüfen und um die Angaben des Anbieters und des Hosters ergänzen.</p>"
                   "<h2>Diese Website</h2><p>Die Website setzt keine Cookies, bindet keine Analysewerkzeuge, keine fremden Schriften und keine Videos von Drittanbietern ein. Beim Aufruf verarbeitet der Hoster technisch notwendige Daten (zum Beispiel IP-Adresse, Zeitpunkt, aufgerufene Seite) in Server-Protokollen.</p>"
                   "<h2>Die App work/place</h2><p>work/place läuft auf deinem Rechner. Es gibt kein Konto und keinen Server von work/place. Ins Internet gehen nur die Abrufe, die du einrichtest (Kalender, News-Quellen), die Suche nach Updates bei GitHub (abschaltbar) und Claude, wenn du es angemeldet hast. Für Claude gelten die Bedingungen von Anthropic.</p>"
                   "<h2>Links zu GitHub</h2><p>Download und Quellcode liegen bei GitHub. Beim Aufruf gelten die Datenschutzbestimmungen von GitHub.</p>"),
 },
 "en": {
  "nav": [("features", "Features"), ("brain", "Second brain"), ("manual", "Manual"), ("install", "Installation")],
  "nav_proj": "Project", "nav_proj_items": [("contribute", "Contribute"), (REPO_URL + "/issues", "Report a bug"), (REPO_URL, "Source code")],
  "nav_sub": "%s submenu", "nav_all": "All chapters at a glance", "nav_film": "Watch the film", "new_win": "opens in a new window", "m_all": "All chapters",
  "dl_btn": "Download", "lang_sel": "Language", "menu": "Menu", "skip": "Skip to content",
  "draft": "Draft, not yet published",
  "foot_tag": "The desktop app that manages your working day. Open source.",
  "foot_cols": [("Product", [("features", "Features"), ("brain", "Second brain"), ("download", "Download"), ("changes", "What's new"), ("home#filme", "Films")]),
                ("Help", [("manual", "Manual"), ("install", "Installation"), ("download#voraussetzungen", "Requirements"), ("data", "Data and security"), ("home#fragen", "FAQ")]),
                ("Project", [("contribute", "Contribute"), (REPO_URL, "Source code on GitHub"), (REPO_URL + "/issues", "Report a bug"), ("imprint", "Imprint"), ("privacy", "Privacy")])],
  "foot_note": "All screenshots show a work/place with made-up sample data.",
  "ch_h": "What's new", "ch_title": "What's new: how work/place has changed",
  "ch_lead": "Every new version of work/place, with what changes for you. The list comes straight from the source code and is current with every update of this website.",
  "ch_ver": "Version", "ch_older": "Show older versions", "ch_note": "Release notes are in English from version 2.4.0. Older ones are in German only.",
  "ch_all": "All earlier versions on GitHub",
  "title_home": "work/place: walk into every meeting prepared. Free for Windows and Mac",
  "desc": "Walk into every meeting prepared, with a clear head. work/place is a free open-source app for Windows and Mac: it uses AI to prepare your meetings, keeps track of commitments and tells you what you haven't thought of yet.",
  "kicker": "Open source for Windows and Mac", "kicker_v": "Version " + VERSION,
  "h1": "Your working day, <span>prepared.</span>",
  "lead": "work/place reads your Obsidian vault and your calendar. Together with Claude it prepares meetings, sorts your dictations and shows you every morning what matters today. You make the decisions.",
  "cta2": "Watch the film",
  "facts": ["Free and open source", "Windows and Mac (preview)", "English and German", "Runs on your computer"],
  "fl1": ("You haven't thought of this yet", "Muster Logistik GmbH", "No contact for five weeks, the board meets next week."),
  "fl2": ("Suggestion", "Add the region?", "According to its own website, Probe Handel KG is based in Musterland.", "Accept", "Later"),
  "fl3": ("Up next", "06:45 Morning briefing · 10:30 Preparation for the data platform meeting"),
  "status": [["hear", "Listening …"], ["think", "Claude is preparing the 10:30 meeting"], ["prep", "Tomorrow's briefing is being written"],
             ["done", "Saved to the daily note"], ["aha", "A hint is waiting for you"]],
  "p_eyebrow": "Principles", "p_h": "An app that thinks ahead and leaves the decision to you.",
  "p_lead": "work/place does a lot in the background. Three rules apply to every automation.",
  "principles": [("You see what is running.", "The status display at the top right shows what is working, what is waiting for your yes and what is planned next."),
                 ("Suggest first, save later.", "Whatever work/place finds out by itself appears as a suggestion with its source. It is saved once you agree, by button or by voice."),
                 ("Nothing gets lost.", "work/place never deletes notes or documents. Whatever should go ends up in the bin folder, every change is logged.")],
  "i_eyebrow": "What's inside", "i_h": "What work/place does on its own.",
  "i_lead": "work/place connects notes, calendar and contacts with an AI assistant that thinks ahead. A selection:",
  "inno": [("claude", "Visible automation", "The status display explains at any time what is happening in the background. The logo moves to match: listening, thinking, done.", "“Running: sorting voice notes”"),
           ("diktat", "Voice first", "One button on every page takes everything: a note, a task, a meeting or an order for a document. The AI sorts it, you confirm with a sentence. Speech recognition runs on your computer.", "“Accept all except Probe Handel.”"),
           ("idee", "You haven't thought of this yet", "Once a day, a hint about something that might slip, such as a client who has gone quiet.", "“No contact for five weeks.”"),
           ("termin", "Meetings prepared", "Before every meeting Claude gathers people, open points and recent conversations. The cheat sheet is right at hand.", "“Open: agree the decision paper”"),
           ("warnung", "Client early warning", "One dot per client shows green, yellow or red, based on last contact, open commitments and next meeting. The thread shows the history.", "“Red: commitment open for 12 days”"),
           ("radar", "Business radar", "Tenders, contract awards and leadership changes become suggestions, along with contacts who can open a door.", "“Who knows whom: Lea Kraus”"),
           ("frist", "Capacity warning", "If little free time is left before commitments fall due, work/place suggests writing time in the largest gap. Only your yes creates the event.", "“Block two hours on Thursday?”"),
           ("notizen", "work/place learns", "Say “Remember: …” and the rule applies to every task for Claude from then on. It is kept readable in a note in your vault.", "“Remember: always send minutes by email.”"),
           ("entscheidung", "What's stuck this week?", "work/place checks every running project for five signals: meeting without preparation, overdue tasks, offer without reply, long silence, no next step.", "“Online shop relaunch: meeting not yet prepared”"),
           ("punkte", "Analysis on demand", "Ask the radar a question. work/place counts the matching numbers, the AI picks the chart that answers it most clearly and suggests three follow-up questions.", "“Which clients haven't had an offer since the summer?”")],
  "f_eyebrow": "Tour", "f_h": "Everything in one place that fits you.",
  "feats": [("heute", "Today", "Your day at a glance: calendar on the left, today's tasks on the right, everything about the selected item in the middle. Below: daily notes, news and events.",
             ["A click on a meeting, task, note, news item or event shows details and matching buttons", "Free time becomes visible and can be planned", "Cheat sheet for the next meeting, always on top"]),
            ("wp", "Projects as a desk", "Every project has its own desk with tasks, meetings, commitments, documents and the people involved.",
             ["Dictate a note, add a task, prepare a meeting in one click", "“What's stuck this week?” and project status by phase", "Tasks for Claude straight from the project"]),
            ("woche", "Calendar with a plan", "One or four weeks as a time grid. Big meetings get planned preparation time, gaps turn into suggestions.",
             ["Outlook or ICS calendar", "Month, year and calendar week always in view", "Preparation for big meetings in view", "Energy curve of the day"]),
            ("kontakte", "Contacts with memory", "Each person is in the database once and belongs to as many clients and organisations as needed. Previous employers stay visible with their period. Plus projects, commitments, conversations and daily notes. The AI looks for missing details on public web pages and suggests them with their source. You accept, edit or reject.",
             ["Sync the address book from your own cloud automatically or take it over as a file, without duplicates", "Lists from A to Z, with filters, groups and sorting", "Suggestions from the first letter", "Assign any number of people to a project, also by voice", "Find and merge duplicate clients, organisations and people, with undo", "Give clients and organisations your own tags, with suggestions from your notes", "Map: click a state to see your organisations there"]),
            ("radar", "Radar with five perspectives", "Relationships, clients, market and topics, surroundings and social media. Each view shows a picture with hints in traffic-light colours below: red means act, yellow keep an eye on it, green is going well.",
             ["“Ask the radar”: any question by voice, the AI picks the right chart", "Clients as a matrix of weight and warmth", "Save analyses and rerun them with fresh numbers"]),
            ("werk", "Documents with Claude", "Presentations, concepts, offers and minutes. You say what you need, work/place gathers the right notes and templates.",
             ["Just dictate the task, also from the header bar", "Your own templates and your client's", "Result as a new file, PDF on request"])],
  "film_eyebrow": "Films", "film_h": "work/place in motion.",
  "film_lead": "Two short films show the app: one gives the overview, one explains the features step by step.",
  "films": [("work/place at a glance", "A day with work/place: what it prepares for you and how it feels. Captions in German, no sound."),
            ("The features explained", "From Today to inbox, projects and editor to the time travel view. Captions in German, no sound.")],
  "film_soon": "Film coming soon", "film_len": "Length",
  "priv_eyebrow": "Your data", "priv_h": "Your notes stay with you.",
  "priv": [("schloss", "Runs locally", "work/place runs on your computer at 127.0.0.1. There is no work/place account and no work/place server."),
           ("notizen", "Markdown stays Markdown", "Everything remains a readable file in your Obsidian vault. You can stop using work/place at any time."),
           ("papierkorb", "No note gets lost", "After every deletion the message offers “Undo”. Before every change a copy goes to the bin folder, and a log records what was changed."),
           ("pfeil", "Clear connections", "Only the sources you set up and the search for updates go online, plus Claude if you have signed in. Claude reads only what a task needs.")],
  "os_eyebrow": "Open source", "os_h": "Free. Open source. Join in.",
  "os_lead": "work/place is freely available on GitHub. You can read the code, adapt it and suggest improvements.",
  "os_btn": "View source code",
  "faq_h": "Frequently asked questions",
  "faq": [("Is there support?", "No. "+recht.KURZ["en"].replace("“Legal notes”", "“Legal notes” in the imprint")),
          ("Why are the hints thin at first?", "work/place learns from what you collect: notes, conversations, contacts, meetings and instructions. On day one that is little, after a few weeks much more. If you bring in existing notes and dictate briefly after meetings, you notice the difference sooner."),
          ("What does work/place cost?", "Nothing. work/place is open source. For the AI features you need a paid §CLAUDE§ plan (Pro or higher); its cost depends on Anthropic's plans."),
          ("Which AI do I need?", "work/place works with §CLAUDE§ by Anthropic. A paid §CLAUDE§ plan (Pro or higher) is required. Other providers are not built in yet. The code is open, extensions via GitHub are welcome."),
          ("Does it work without Claude?", "Yes. Without Claude, work/place still shows meetings, tasks, notes, contacts and analyses. Preparations, briefings and documents need Claude."),
          ("Can I try work/place first?", "Yes. At the first start, work/place creates an example with an invented consulting firm if you like. A tour with eight stations shows the day, meeting preparation, dictation, inbox, projects, tasks and radar. You need neither AI, calendar nor notes of your own for it."),
          ("How long does setup take?", "Usually a few minutes. Installieren.cmd sets everything up, then an assistant walks you through notes folder, profile, Claude, appearance, calendar and backup."),
          ("Do I need to know Obsidian?", "No. If you don't have a vault yet, create an empty one in Obsidian. The setup assistant builds the folders and templates."),
          ("Does work/place run on a Mac?", "Yes, as a preview from macOS 12. Main window, cheat sheet, menu bar icon, keyboard shortcuts, calendar and dictation work as on Windows. Notifications have no buttons on the Mac. The Mac version is so far tested automatically, not yet by hand on a real Mac. There is no Linux version."),
          ("Are my notes uploaded?", "No. work/place sends your notes to no service of its own. Claude reads only the content a task needs, and only if you have signed in to Claude."),
          ("What is the best way to use work/place?", "With your voice. Every page has a dictate button, dictations are recognised locally. Mouse and keyboard work just as well.")],
  "end_h": "Ready for a prepared day?", "end_p": "Download, run Installieren.cmd, the assistant does the rest.",
  "title_features": "Features", "fx_h": "All features at a glance",
  "fx_lead": "work/place organises your working day into areas. Each area has its own page in the manual.",
  "fx_auto_h": "What runs in the background", "fx_auto_p": "work/place does a lot by itself while you work. These seven steps show what that is and when you are asked. Click a line for the details.",
  "day_h": "A normal day", "each": "Every setting explained", "good": "Good to know",
  "aw_eyebrow": "How it works", "aw_md_h": "What are Markdown files?", "aw_md_p": "Plain text files ending in .md. A few characters take care of the formatting. Any text editor can open them, even many years from now.",
  "aw_fragen": [("Where are my notes?", "In an ordinary folder on your computer.", "You can open, copy and back up the folder in your file manager at any time. There is no work/place account and no work/place server."),
                ("What does the AI do?", "It reads what a request needs and writes a draft.", "For example a meeting preparation, a briefing or a document. For this, the request and the notes read for it are sent encrypted to the AI provider. The answer comes back to your computer."),
                ("What works without AI?", "Searching, counting, reminding, organising and writing down what you say.", "All of this happens on your computer, including speech recognition."),
                ("Who decides?", "You do. Suggestions only apply after your yes.", "The AI deletes nothing, sends nothing and posts nothing. Before every change to a note, a copy goes to the bin."),
                ("What if I stop using it?", "All notes stay readable.", "They are normal text files. You don't need a particular program for them.")],
  "aw_data": "Data and security in detail", "aw_more": "More in the handbook", "up_h": "Update with a right-click.", "up_dl": "Go to download",
  "fx_areas_h": "The areas of the app", "fx_more": "Read in the manual",
  "fx_film": "Film: The features explained",
  "sign_eyebrow": "The sign", "sign_h": "A person at a desk, seen from above.",
  "sign_p": "Inside the w of the sign a person sits at their workplace: the yellow trapezoid in the middle is the head, the strokes left and right are the arms, the frame is the desk.",
  "sign_p2": "The head shows what work/place is doing. Its colour changes with the state of the app, in the taskbar as well as in the window. So you can see at a glance whether the app is listening, working or has something for you.",
  "sign_states": ["Ready", "Listening", "AI at work", "Preparing", "Saved", "New hint", "Aha moment", "Dictation from phone", "Paused", "Offline"],
  "fx_other_h": "Also", "fx_other": [("Bilingual", "English and German, chosen in the assistant or in the settings. Claude answers in the chosen language."),
                                       ("Your background", "Nine pictures or a photo of your own, with surfaces like glass on top. You choose how clear the glass is, light or dark, and which symbols you see."),
                                       ("The size you need", "Make text, buttons and pictures larger or smaller together, from 80 to 150 %: with Ctrl and + or −, with the mouse wheel or with a slider. The size stays saved."),
                                       ("Phone app", "Dictate, see your day, meetings, projects, clients, news and events on your phone, end-to-end encrypted via your own web address. Pair once, then unlock with face recognition or fingerprint."),
                                       ("Found quickly", "A number such as A-12 or P-3 in the search field opens the task or project. The manual has its own search field."),
                                       ("Works with the keyboard", "Dialogs and menus can be used without a mouse. The selected button is clearly marked."),
                                       ("One database for everything", "Tasks, commitments, appointments, projects, people and organisations each have a fixed number. What you change on one page shows on all others at once. New tasks from notes are added on their own. For tasks without a project work/place suggests the right one, and you merge possible duplicates with one click. An appointment keeps its project, participants and note even after it is moved. Every day work/place checks that everything fits together and offers repairs with one click."),
                                       ("Backup", "A ZIP of your vault on a schedule into a folder of your choice. If you like, work/place deletes old backups after the period or beyond the size limit you set; the latest always stay.")],
  "title_download": "Download", "d_h": "Download work/place",
  "d_lead": "Free, no account, for Windows and Mac (preview). The installer sets up everything it needs and starts the setup assistant.",
  "d_btn": "Download ZIP from GitHub", "d_ver": "Current version " + VERSION,
  "d_steps_h": "Windows in four steps",
  "d_steps": [("Download and unpack the ZIP", "For example to <code>Documents\\Workplace</code>."),
              ("Double-click Installieren.cmd", "Windows may ask whether the file may run. An installation window then shows the progress."),
              ("Wait a moment", "It looks for Python, sets up its own environment, creates shortcuts and starts the app. The first time takes a few minutes."),
              ("Follow the setup assistant", "Choose language and notes folder, then profile, Claude, appearance, calendar, news and backup. Almost everything can be skipped, existing files are never overwritten.")],
  "d_mac_h": "Mac (preview) in four steps",
  "d_mac": [("Install Python", "Python 3.10 to 3.13 from python.org or with Homebrew, macOS 12 or later."),
            ("Download and unpack the same ZIP", "There is no separate Mac download."),
            ("Open “Installieren (Mac).command”", "Right-click › Open, or in Terminal <code>sh install.sh</code>. work/place installs into your Applications folder."),
            ("Grant permissions", "On first dictation macOS asks for the microphone. For the shortcuts ⌃⌥ Space, N, C and H allow access under System Settings › Privacy & Security › Accessibility.")],
  "d_inst": "First time? Guide with every click",
  "d_terms_h": "Free, without support and without warranty",
  "d_terms_more": "Read the legal notes",
  "d_mac_note": "The Mac version is a preview: installation, start and cheat sheet are tested automatically, operation on a real Mac not yet by hand. Feedback is welcome on GitHub.",
  "d_req_h": "Requirements",
  "d_req": [("Windows 10 or 11 or macOS 12", "The Mac version is a preview."), ("Python 3.10 to 3.13", "Windows: if it is missing, the installer offers to install Python 3.12 with winget. Mac: from python.org or with Homebrew."),
            ("Obsidian with a vault", "An empty vault is enough."), ("A §CLAUDE§ plan for the AI", "Paid plan (Pro, Max, Team or Enterprise) or a Console account with credit. The free account is not enough. The setup assistant installs the required program §CLAUDE§ Code with one click, then you sign in once in the browser. Without AI, meetings, tasks and notes still work."),
            ("Optional: calendar link", "A published Outlook calendar or an ICS link."), ("About 1 GB of free space", "Speech recognition downloads a model of about 500 MB on first dictation.")],
  "d_where_h": "Where your data lives",
  "d_where": [("Program (Windows)", "<code>%LOCALAPPDATA%\\Programs\\Workplace</code>"), ("Data (Windows): settings, profile picture, backups, logs", "<code>%LOCALAPPDATA%\\Workplace</code>"), ("Program (Mac)", "<code>~/Applications/Workplace.app</code>"), ("Data (Mac)", "<code>~/Library/Application Support/Workplace</code>"), ("Your notes", "in your Obsidian vault, as before")],
  "d_upd_h": "Update and remove",
  "d_upd": "Right-click the work/place icon next to the clock (Mac: in the menu bar), then “Check for update”. work/place gets the new version from GitHub. It tells you by itself when there is one. You can also do it by hand: download the new version, unpack it and run <code>Installieren.cmd</code> again (Mac: <code>install.sh</code>). Only the program is replaced, your settings and data stay. <code>Deinstallieren.cmd</code> removes the program and shortcuts; your data stays unless you explicitly agree.",
  "d_cc": "Using Claude Code? You can ask Claude to fetch the repository and run <code>Installieren.cmd</code>. You only confirm the Python question and access to the repository yourself.",
  "title_manual": "Manual", "m_h": "Manual", "m_lead": "The same texts as the manual inside the app, with screenshots. In the app, open it from the sidebar or the “?” at the top right.",
  "how": "How it works", "vault": "In the vault", "rule": "Basic rule: work/place never deletes notes or documents. Before every change a copy goes to the bin.",
  "prev": "Previous", "next": "Next", "shot_cap": "Screenshot with sample data", "all_ch": "All chapters",
  "title_imprint": "Imprint", "title_privacy": "Privacy",
  "imprint_body": "<p class='note'>Placeholder. The legal notice (name, address, contact) will be added before publication.</p>",
  "privacy_body": ("<p class='note'>Draft. To be checked before publication and completed with the details of the provider and the host.</p>"
                   "<h2>This website</h2><p>This website sets no cookies and embeds no analytics, no third-party fonts and no third-party videos. When you visit, the host processes technically necessary data (such as IP address, time, page requested) in server logs.</p>"
                   "<h2>The work/place app</h2><p>work/place runs on your computer. There is no work/place account and no work/place server. Only the sources you set up (calendar, news sources) and the search for updates on GitHub (can be turned off) go online, plus Claude if you have signed in. Anthropic's terms apply to Claude.</p>"
                   "<h2>Links to GitHub</h2><p>Download and source code are hosted on GitHub. GitHub's privacy policy applies there.</p>"),
 },
}

# ---------------------------------------------------------------- Bausteine


def rel(frm, to):
    """Relativer Link von Seite frm zu Ziel to (beide relativ zu site/)."""
    if to.startswith("http"):
        return to
    anchor = ""
    if "#" in to:
        to, anchor = to.split("#", 1)
        anchor = "#" + anchor
    depth = frm.count("/")
    return "../" * depth + to + anchor


def link(lang, frm, key):
    if key.startswith("http"):
        return key
    k, _, a = key.partition("#")
    tgt = PAGES[k][0 if lang == "de" else 1] if k in PAGES else k
    return rel(frm, tgt + ("#" + a if a else ""))


def _abs(p):
    p = "" if p == "index.html" else p[:-10] if p.endswith("/index.html") else p
    return SITE_URL + "/" + p


def head_extra(lang, path, other):
    if not LIVE:
        return ('<meta name="robots" content="noindex">\n'
                '<link rel="alternate" hreflang="%s" href="%s">' % ("en" if lang == "de" else "de", rel(path, other)))
    de, en = (path, other) if lang == "de" else (other, path)
    return ('<link rel="canonical" href="%s">\n<meta property="og:url" content="%s">\n'
            '<link rel="alternate" hreflang="de" href="%s">\n<link rel="alternate" hreflang="en" href="%s">\n'
            '<link rel="alternate" hreflang="x-default" href="%s">\n%s\n%s' % (_abs(path), _abs(path), _abs(de), _abs(en), _abs(de), GOOGLE_VERIFY, UMAMI))


def chapters_cached(lang, _c={}):
    if lang not in _c:
        _c[lang] = chapters(lang)
    return _c[lang]


FX_ICON = {"film": "praesentation", "vorbereitet": "termin", "schreibtisch": "projekte", "dokumente": "dokumente", "unterwegs": "unterwegs", "markt": "radar",
           "hintergrund": "claude", "arbeitsweise": "schloss", "updates": "update", "bereiche": "board", "zeichen": "look"}


def submenu(lang, path, key):
    """Inhalt des Untermenüs zu einem Menüpunkt. Die Einträge kommen aus denselben Listen wie die Seiten selbst."""
    T = TXT[lang]
    a = lambda k, t, i="": '<a href="%s">%s%s</a>' % (link(lang, path, k), pk(i) if i else "", E(t))
    if key == "features":
        return "".join(a("features#" + k, t, FX_ICON[k]) for k, t in [("film", T["nav_film"])] + list(start.S[lang]["fx_jump"]))
    if key == "install":
        return "".join(a("install#" + k, t) for k, t in installation.T[lang]["menu"])
    if key == "project":
        return "".join(a(k, t) for k, t in T["nav_proj_items"])
    if key == "manual":
        byid = {c["id"]: c for c in chapters_cached(lang)}
        out = '<a class="all" href="%s">%s →</a>' % (link(lang, path, "manual"), E(T["nav_all"]))
        grp = {g: (t, ids) for g, t, ids in HB_GRP}
        spalten = [["auto", "day"], ["work"], ["look", "analysis", "system"], ["settings"]]   # breites Fenster: Gruppen nebeneinander
        spalten[2] += [g for g in grp if not any(g in x for x in spalten)]
        for sp in spalten:
            out += '<div class="sc%s">' % (" s2" if sp == ["settings"] else "")
            for g in sp:
                t, ids = grp[g]
                out += '<div class="sg"><a class="sgh" href="%s">%s</a>%s</div>' % (link(lang, path, "manual#g-" + g), E(tr(lang, t)), "".join(
                '<a href="%s">%s</a>' % (rel(path, hb_path(lang, i)), E(kurz(byid[i]))) for i in ids if i in byid))
            out += "</div>"
        return out
    return ""


def nav_html(lang, path, cur):
    """Hauptmenü. Die Seite selbst ist ein Link, der Pfeil daneben klappt das Untermenü auf (Maus, Tastatur, Handy)."""
    T = TXT[lang]
    pfeil = '<svg viewBox="0 0 12 8" width="11" height="8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1.5 1.5L6 6l4.5-4.5"/></svg>'
    out = ""
    for k, t in list(T["nav"]) + [("project", T["nav_proj"])]:
        sub = submenu(lang, path, k)
        on = ' class="on" aria-current="page"' if k == cur else ""
        if not sub:
            out += '<div class="ni"><a href="%s"%s>%s</a></div>' % (link(lang, path, k), on, E(t))
            continue
        if k == "project":   # keine eigene Seite: der ganze Punkt klappt auf
            kopf = '<button type="button" class="nb%s" aria-expanded="false" aria-controls="sub-%s">%s%s</button>' % (" on" if cur == "contribute" else "", k, E(t), pfeil)
        else:
            kopf = '<a href="%s"%s>%s</a><button type="button" class="nb" aria-expanded="false" aria-controls="sub-%s" aria-label="%s">%s</button>' % (
                link(lang, path, k), on, E(t), k, E(T["nav_sub"] % t), pfeil)
        out += '<div class="ni has%s">%s<div class="sub sub-%s" id="sub-%s">%s</div></div>' % (" wide" if k == "manual" else "", kopf, k, k, sub)
    return out


def lang_html(lang, path, other):
    """Beide Sprachen mit Flagge, die aktive hervorgehoben. SVG statt Emoji, weil Windows keine Flaggen-Emojis zeigt."""
    out = ""
    for k, t, f in (("de", "Deutsch", "de"), ("en", "English", "gb")):
        on = k == lang
        out += '<a href="%s" lang="%s" hreflang="%s"%s><img src="%s" alt="" width="21" height="14">%s</a>' % (
            rel(path, path if on else other), k, k, ' class="on" aria-current="true"' if on else "", rel(path, "assets/img/flagge-%s.svg" % f), t)
    return '<div class="lang" role="group" aria-label="%s">%s</div>' % (E(TXT[lang]["lang_sel"]), out)


def externe_links(html, lang):
    """Links zu anderen Websites öffnen ein neues Fenster, mit Hinweis für Vorleseprogramme."""
    def neu(m):
        attr = re.sub(r'\s(?:target|rel)="[^"]*"', "", m.group(1))
        return '<a%s target="_blank" rel="noopener">%s<span class="vh"> (%s)</span></a>' % (attr, m.group(3), E(TXT[lang]["new_win"]))
    return re.sub(r'<a((?=[^>]*\shref="(https?://[^"]*)")[^>]*)>(.*?)</a>', lambda m: m.group(0) if m.group(2).startswith(SITE_URL) else neu(m), html, flags=re.S)


def layout(lang, path, other, title, body, cur="", desc=None):
    T = TXT[lang]
    A = lambda p: rel(path, "assets/" + p)
    nav = nav_html(lang, path, cur)
    cols = "".join("<div><h4>%s</h4>%s</div>" % (E(h), "".join('<a href="%s">%s</a>' % (link(lang, path, k), E(t)) for k, t in items)) for h, items in T["foot_cols"])
    full = title if title.startswith("work/place") else "%s · work/place" % title
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(full)}</title>
{head_extra(lang, path, other)}
<meta name="description" content="{E(desc or T['desc'])}">
<link rel="icon" href="{A('img/zeichen.svg')}" type="image/svg+xml">
<link rel="apple-touch-icon" href="{A('img/apple-touch-icon.png')}">
<meta name="apple-mobile-web-app-title" content="Website">
<meta property="og:title" content="{E(full)}">
<meta property="og:description" content="{E(desc or T['desc'])}">
<meta property="og:image" content="{SITE_URL + '/assets/img/og.jpg' if LIVE else A('img/og.jpg')}">
<link rel="stylesheet" href="{A('site.css')}">
</head>
<body>
<a class="skip" href="#inhalt">{E(T['skip'])}</a>
{'' if LIVE else '<div class="draft">' + E(T['draft']) + '</div>'}
<header class="top"><div class="wrap">
 <a class="brand" href="{link(lang, path, 'home')}"><img src="{A('img/zeichen.svg')}" alt="" width="34" height="34"><span>work<i>/</i>place</span></a>
 <button type="button" class="menu" aria-expanded="false" aria-controls="nav">{E(T['menu'])}</button>
 <nav class="nav" id="nav">{nav}{lang_html(lang, path, other)}
 <a class="btn p" href="{link(lang, path, 'download')}"{' aria-current="page"' if cur == 'download' else ''}>{E(T['dl_btn'])}</a></nav>
</div></header>
<main id="inhalt">
{body}
</main>
<footer class="foot"><div class="wrap">
 <div class="cols"><div><a class="brand" href="{link(lang, path, 'home')}"><img src="{A('img/zeichen-dunkel.svg')}" alt="" width="34" height="34"><span>work<i>/</i>place</span></a><p>{E(T['foot_tag'])}</p></div>{cols}</div>
 <div class="legal"><span>work/place {VERSION} · Open Source</span><span>{E(T['foot_note'])}</span></div>
</div></footer>
<script src="{A('site.js')}" defer></script>
</body>
</html>
"""


def img(lang, path, name, alt, cls="shot", zoom=True, lazy=True):
    src = rel(path, "bilder/%s/%s.jpg" % (lang, name))
    tag = '<img src="%s" alt="%s"%s width="1800" height="1125">' % (src, E(alt), ' loading="lazy" decoding="async"' if lazy else "")
    return '<a class="%s" href="%s">%s</a>' % (cls, src, tag) if zoom else '<div class="%s">%s</div>' % (cls, tag)


DESIGNS = {"de": [("morning", "Morgenlicht"), ("gold", "Goldstunde"), ("milk", "Milch"), ("mountains", "Nebelberge"), ("dusk", "Abendrot"), ("night", "Nacht")],
           "en": [("morning", "Morning light"), ("gold", "Golden hour"), ("milk", "Milk"), ("mountains", "Misty mountains"), ("dusk", "Sunset"), ("night", "Night")]}


def picture_tabs(lang, path, items, label):
    """Bilder zum Durchklicken: wechseln von selbst und per Klick (site.js), ein Klick auf das Bild öffnet es groß.

    items: (Bildname, Beschriftung). Nur das erste Bild lädt sofort, die übrigen holt site.js bei Bedarf (data-src).
    Liegt neben dem Bild eine Schleife loop-<Bildname>.mp4 (record_loops.js), läuft sie stumm über dem Standbild. Mit reduzierter Bewegung bleibt das Standbild."""
    src = lambda k: rel(path, "bilder/%s/%s.jpg" % (lang, k))
    for k, _ in items:
        if not (HERE / "bilder" / lang / (k + ".jpg")).is_file():
            sys.exit("Abbruch: website/bilder/%s/%s.jpg fehlt." % (lang, k))
    tabs = "".join('<button type="button" aria-pressed="%s"%s>%s</button>' % ("false" if i else "true", "" if i else ' class="on"', E(n)) for i, (_, n) in enumerate(items))
    slides, loops = [], 0
    for i, (k, n) in enumerate(items):
        phone = k.startswith("handy-")
        pic = lambda q, alt, size: '<img %s="%s" alt="%s" decoding="async"%s %s>' % ("data-src" if i else "src", src(q), E(alt), "" if i else ' loading="lazy"', size)
        if phone:      # gewähltes Handy vorn, das nächste dahinter
            inner = pic(k, n, 'width="780" height="1600"') + pic(items[(i + 1) % len(items)][0], "", 'width="780" height="1600"')
        elif k == "spick":      # der Spickzettel liegt vor der Heute-Seite, wie am Bildschirm
            inner = pic("heute", "", 'width="1800" height="1125"') + pic(k, n, 'width="760" height="1120"')
        else:
            inner = pic(k, n, 'width="1800" height="1125"')
        target, loop = src(k), HERE / "bilder" / lang / ("loop-%s.mp4" % k)
        if loop.is_file():
            target, loops = rel(path, "bilder/%s/%s" % (lang, loop.name)), loops + 1
            inner += '<video data-src="%s" muted loop playsinline preload="none" aria-hidden="true" tabindex="-1"></video>' % target
        cls = " ".join(c for c in ("" if i else "on", "phones" if phone else "portrait" if k == "spick" else "") if c)
        slides.append('<a href="%s"%s>%s</a>' % (target, ' class="%s"' % cls if cls else "", inner))
    words = ("Bewegung anhalten", "Bewegung abspielen") if lang == "de" else ("Pause the motion", "Play the motion")
    button = '<button type="button" class="dpause" data-pause="%s" data-play="%s" aria-label="%s" title="%s" hidden></button>' % (words + words[:1] * 2) if loops else ""
    return '<div class="dsw"><div class="dtabs" role="group" aria-label="%s">%s</div><div class="dimgs shot">%s%s</div></div>' % (E(label), tabs, "".join(slides), button)


def pictures(lang, path, key):
    """Die Bilder einer Wirkung (start.PICTURES); „anpassen“ zeigt dieselbe Seite vor sechs Hintergründen."""
    label = next(w["k"] for w in start.S[lang]["wirk"] if w["id"] == key)
    if key == "anpassen":
        return picture_tabs(lang, path, [("design-" + k, n) for k, n in DESIGNS[lang]], label)
    return picture_tabs(lang, path, [(k, de if lang == "de" else en) for k, de, en in start.PICTURES[key]], label)


def film_len(f):
    """Länge eines Films als m:ss, wenn ffprobe vorhanden ist; sonst leer."""
    import subprocess
    try:
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                 capture_output=True, text=True, timeout=20).stdout.strip())
    except Exception:
        return ""
    d = int(d + 0.5)
    return "%d:%02d" % (d // 60, d % 60)


def films(lang, path, which=(0, 1)):
    T = TXT[lang]
    out = []
    for i in which:
        h, p = T["films"][i]
        poster = rel(path, "bilder/%s/%s.jpg" % (lang, "heute" if i == 0 else "wp"))
        name = ("werbung", "funktionen")[i]
        src = vtt = mob = chap = dur = ""
        for lg in (lang, "de"):          # englischer Film fehlt noch: deutschen zeigen
            if (HERE / "film" / ("%s-%s.mp4" % (name, lg))).exists():
                src = rel(path, "assets/film/%s-%s.mp4" % (name, lg))
                dur = film_len(HERE / "film" / ("%s-%s.mp4" % (name, lg)))
                if (HERE / "film" / ("%s-%s.vtt" % (name, lg))).exists():
                    vtt = rel(path, "assets/film/%s-%s.vtt" % (name, lg))
                if (HERE / "film" / ("%s-%s-kapitel.vtt" % (name, lg))).exists():
                    chap = rel(path, "assets/film/%s-%s-kapitel.vtt" % (name, lg))
                if (HERE / "film" / ("%s-%s-hochkant.mp4" % (name, lg))).exists():
                    mob = rel(path, "assets/film/%s-%s-hochkant.mp4" % (name, lg))
                if (HERE / "film" / ("%s-%s-poster.jpg" % (name, lg))).exists():
                    poster = rel(path, "assets/film/%s-%s-poster.jpg" % (name, lg))
                break
        soon = "" if src else '<span class="soon">%s</span>' % E(T['film_soon'])
        out.append(f"""<div class="film rv" data-src="{src}" data-src-m="{mob}" data-vtt="{vtt}" data-chap="{chap}" id="film{i + 1}"><div class="ph" role="img" aria-label="{E(h)}"><img class="bg" src="{poster}" alt="" loading="lazy">{soon}<span class="play"></span></div>
<div class="meta"><h3>{E(h)}</h3><p>{E(p)}</p>{'<p class="dur">%s %s %s</p>' % (E(T['film_len']), dur, 'Min.' if lang == 'de' else 'min') if dur else ''}</div></div>""")
    return "".join(out)


# Keine fremden Produktnamen auf der Website (Vorgabe des Inhabers). Windows (Plattform) und
# GitHub (Ablage von Code und Download) bleiben, weil sie für Download und Quellcode nötig sind.
NEUTRAL = {
 "de": [
  ("als Word-Datei", "als Dokument"), ("als Word und PDF", "als Dokument und PDF"),
  # Handbuch der Einstellungen: Die App nennt hier die Dienste beim Namen, die Website nicht
  ("Sonnet ist schnell und empfohlen. Opus arbeitet gründlicher und verbraucht mehr von deinem Kontingent.", "Zur Wahl stehen ein schnelles Modell (empfohlen) und ein gründlicheres, das mehr von deinem Kontingent verbraucht."),
  ("LinkedIn, Posten</b> Du legst auf developer.linkedin.com eine eigene App an", "Berufliches Netzwerk, Posten</b> Du legst im Entwicklerbereich des Netzwerks eine eigene App an"),
  ("LinkedIn, Umweg über eine eigene App</b> Mit deinem privaten LinkedIn-Konto allein geht die Verbindung nicht. Du legst einmal selbst eine App bei LinkedIn Developers an", "Berufliches Netzwerk, Umweg über eine eigene App</b> Mit deinem privaten Konto allein geht die Verbindung nicht. Du legst einmal selbst eine App im Entwicklerbereich des Netzwerks an"),
  ("LinkedIn, Lesen</b>", "Berufliches Netzwerk, Lesen</b>"),
  ("<b>Mastodon</b> Adresse deines Servers", "<b>Kurznachrichtendienst mit eigenem Server</b> Adresse deines Servers"),
  ("<b>Bluesky</b>", "<b>Kurznachrichtendienst mit App-Passwort</b>"),
  ("Outlook-Kategorien (Farben)", "Kategorien (Farben)"),
  ("Outlook-Kalender (HTML)</b> Der Link eines veröffentlichten Outlook-Kalenders. Du findest ihn in Outlook im Browser unter", "Veröffentlichter Kalender (HTML)</b> Der Link eines veröffentlichten Kalenders. Du findest ihn in deinem Kalenderprogramm im Browser, meist unter"),
  ("eines beliebigen Kalenders, zum Beispiel aus Outlook, Google oder iCloud.", "eines beliebigen Kalenders. Fast jedes Kalenderprogramm bietet ihn an."),
  ("+ Google-News-Suche", "+ News-Suche"), ("Google News durchsuchen</b>", "Nachrichtensuche</b>"), ("die größten Orte an Google, aber", "die größten Orte an den Suchdienst, aber"), ("Region, Google-Suche,", "Region, Nachrichtensuche,"),
  ("in der eigenen Ansicht oder im Vault. Die Wahl", "in der eigenen Ansicht oder in einem Notizprogramm. Die Wahl"),
  ("Obsidian ist nur wählbar, wenn es", "Das Notizprogramm ist nur wählbar, wenn es"),
  ("Andere KI-Anbieter, zum Beispiel ChatGPT, sind", "Andere KI-Anbieter sind"),
  ("Du brauchst Windows 10 oder 11 und Obsidian (kostenlos). Für Vorbereitungen, Briefings und Dokumente zusätzlich Claude Desktop mit Claude Code.",
   "Du brauchst Windows 10 oder 11 oder einen Mac mit macOS 12 (Vorschau) und einen Ordner für deine Notizen. Für Vorbereitungen, Briefings und Dokumente zusätzlich ein bezahltes §CLAUDE§-Abo."),
  ("Für die KI-Funktionen brauchst du Claude Desktop mit Claude Code und ein dafür passendes Claude-Konto; dessen Kosten richten sich nach dem Angebot von Anthropic.",
   "Für die KI-Funktionen brauchst du einen KI-Assistenten; dessen Kosten richten sich nach dem Angebot des jeweiligen Anbieters."),
  ("Muss ich Obsidian schon kennen?", "Brauche ich ein bestimmtes Notizprogramm?"),
  ("Nein. Hast du noch keinen Vault, legst du in Obsidian einen leeren an.", "Nein. work/place arbeitet mit einem gewöhnlichen Ordner voller Textdateien (Vault). Hast du noch keinen, legst du einen leeren Ordner an."),
  ("Geht es auch ohne Claude?", "Geht es auch ohne KI?"),
  ("Claude Desktop mit Claude Code", "Ein KI-Assistent auf deinem Rechner"),
  ("Obsidian mit einem Vault", "Ein Ordner für deine Notizen (Vault)"),
  ("Du nutzt Claude Code? Dann kannst du Claude bitten,", "Du nutzt einen KI-Assistenten für Code? Dann kannst du ihn bitten,"),
  ("„In Claude erstellen“ öffnet die Claude-App, „Im Hintergrund“", "Auf Wunsch öffnet sich die KI-App, „Im Hintergrund“"),
  ("ohne Obsidian", "ohne weiteres Programm"),
  ("Obsidian-Vault", "Vault"), ("in Obsidian", "im Vault"),
  ("Ein veröffentlichter Outlook-Kalender oder ein ICS-Link.", "Ein veröffentlichter Kalender als ICS-Link."),
  ("nicht in Outlook", "nicht in deinen Kalender"),
  ("Auch vom Handy über Nextcloud", "Auch vom Handy über deinen Cloud-Ordner"),
  ("Handy über Nextcloud", "Handy über einen Cloud-Ordner"),
  ("in einem Nextcloud-Ordner", "in einem Cloud-Ordner"),
  ("LinkedIn-Beiträge", "Beiträge für berufliche Netzwerke"), ("Beiträge für LinkedIn", "Beiträge für berufliche Netzwerke"),
  ("aus dem LinkedIn-Export", "aus dem Kontakt-Export deines beruflichen Netzwerks"),
  ("OpenStreetMap oder einer Websuche mit Claude", "freien Kartendaten oder einer Websuche der KI"),
  ("Endet die Anmeldung der KI oder bei LinkedIn bald", "Endet die Anmeldung der KI oder bei einem sozialen Netzwerk bald"),
  (", auch aus Outlook, wenn du den Kalender dort veröffentlichst", ", auch aus deinem Mail-Programm, wenn du den Kalender dort veröffentlichst"),
  ("OpenStreetMap oder einer Websuche mit der KI", "freien Kartendaten oder einer Websuche der KI"),
  ("Claude abgemeldet", "KI nicht angemeldet"),
  ("und Claude, wenn du es angemeldet hast. Claude liest", "und die KI, wenn du sie eingerichtet hast. Sie liest"),
  ("und nur wenn du Claude angemeldet hast", "und nur, wenn du sie eingerichtet hast"),
  ("Claude liest nur die Inhalte", "Die KI liest nur die Inhalte"),
  ("Claude und Kalender testen", "KI und Kalender testen"), ("Kalender und Claude", "Kalender und KI"),
  ("Spickzettel, Claude und Update", "Spickzettel, KI und Update"),
  ("Websuche mit Claude", "Websuche der KI"),
  ("an Claude", "an die KI"), ("gibt Claude den Auftrag", "gibt der KI den Auftrag"), ("gibt Claude zusätzlichen", "gibt der KI zusätzlichen"),
  ("Vorschläge von Claude", "Vorschläge der KI"), ("brauchen Claude", "brauchen die KI"),
  ("Ohne Claude", "Ohne KI"), ("ohne Claude", "ohne KI"), ("wenn Claude arbeitet", "wenn die KI arbeitet"),
  ("Claude-App", "KI-App"), ("Claude-Konto", "KI-Zugang"),
  ("„Alles übernehmen außer Musterstadt“ oder „Beispielhausen ist Bayern“", "„Alles übernehmen außer Probe Handel“ oder „Muster Logistik sitzt in Bayern“"),
  ("Signalwörtern wie Ausschreibung oder Förderaufruf", "Signalwörtern wie Ausschreibung oder Vergabe"),
  ("und Claude, wenn du es angemeldet hast. Für Claude gelten die Bedingungen von Anthropic.", "und die KI, wenn du sie eingerichtet hast. Für die KI gelten die Bedingungen ihres Anbieters."),
  ("Word und PowerPoint öffnen im Programm", "Office-Dateien öffnen im passenden Programm"),
 ],
 "en": [
  ("as a Word file", "as a document"), ("as Word file", "as document"),
  # Handbuch der Einstellungen: Die App nennt hier die Dienste beim Namen, die Website nicht
  ("Sonnet is fast and recommended. Opus works more thoroughly and uses more of your quota.", "You can choose between a fast model (recommended) and a more thorough one that uses more of your quota."),
  ("LinkedIn, posting</b> You create your own app on developer.linkedin.com", "Professional network, posting</b> You create your own app in the network's developer area"),
  ("LinkedIn, detour via your own app</b> The connection does not work with your private LinkedIn account alone. You create an app at LinkedIn Developers once", "Professional network, detour via your own app</b> The connection does not work with your private account alone. You create an app in the network's developer area once"),
  ("LinkedIn, reading</b>", "Professional network, reading</b>"),
  ("<b>Mastodon</b> The address", "<b>Short message service with its own server</b> The address"),
  ("<b>Bluesky</b>", "<b>Short message service with an app password</b>"),
  ("Outlook categories (colours)", "Categories (colours)"),
  ("Outlook calendar (HTML)</b> The link of a published Outlook calendar. You find it in Outlook in the browser under", "Published calendar (HTML)</b> The link of a published calendar. You find it in your calendar program in the browser, usually under"),
  ("of any calendar, for example from Outlook, Google or iCloud.", "of any calendar. Almost every calendar program offers one."),
  ("+ Google News search", "+ News search"), ("Search Google News</b>", "News search</b>"), ("the largest places go to Google, but", "the largest places go to the search service, but"), ("region, Google search,", "region, news search,"),
  ("in its own view or in the vault. The choice", "in its own view or in a note-taking program. The choice"),
  ("Obsidian can only be chosen if it", "The note-taking program can only be chosen if it"),
  ("Other AI providers, for example ChatGPT, are", "Other AI providers are"),
  ("You need Windows 10 or 11 and Obsidian (free). For preparations, briefings and documents also Claude Desktop with Claude Code.",
   "You need Windows 10 or 11 or a Mac with macOS 12 (preview) and a folder for your notes. For preparations, briefings and documents also a paid §CLAUDE§ plan."),
  ("For the AI features you need Claude Desktop with Claude Code and a suitable Claude account; its cost depends on Anthropic's plans.",
   "For the AI features you need an AI assistant; its cost depends on the provider's plans."),
  ("For the AI features you need Claude Desktop with Claude Code and a suitable Claude account; its cost depends on Anthropic&#x27;s plans.",
   "For the AI features you need an AI assistant; its cost depends on the provider&#x27;s plans."),
  ("Do I need to know Obsidian?", "Do I need a particular notes app?"),
  ("No. If you don't have a vault yet, create an empty one in Obsidian.", "No. work/place works with an ordinary folder of text files (vault). If you don't have one yet, create an empty folder."),
  ("No. If you don&#x27;t have a vault yet, create an empty one in Obsidian.", "No. work/place works with an ordinary folder of text files (vault). If you don&#x27;t have one yet, create an empty folder."),
  ("Does it work without Claude?", "Does it work without AI?"),
  ("Claude Desktop with Claude Code", "An AI assistant on your computer"),
  ("Obsidian with a vault", "A folder for your notes (vault)"),
  ("Using Claude Code? You can ask Claude to", "Using an AI coding assistant? You can ask it to"),
  ("“Create in Claude” opens the Claude app, “In the background”", "Optionally the AI app opens; “In the background”"),
  ("without Obsidian", "without any other app"),
  ("Obsidian vault", "vault"), ("in Obsidian", "in the vault"),
  ("A published Outlook calendar or an ICS link.", "A published calendar as an ICS link."),
  ("not in Outlook", "not in your calendar"),
  ("From your phone via Nextcloud too", "From your phone via your cloud folder too"),
  ("Phone via Nextcloud", "Phone via a cloud folder"),
  ("in a Nextcloud folder", "in a cloud folder"),
  ("LinkedIn posts", "posts for professional networks"), ("Ideas for LinkedIn posts", "Ideas for posts for professional networks"),
  ("from the LinkedIn export", "from your professional network's contact export"),
  ("OpenStreetMap or a web search with Claude", "open map data or a web search by the AI"),
  ("If the AI sign-in or the LinkedIn sign-in ends soon", "If the AI sign-in or a social network sign-in ends soon"),
  (", also from Outlook if you publish the calendar there", ", also from your mail program if you publish the calendar there"),
  ("OpenStreetMap or a web search with the AI", "open map data or a web search by the AI"),
  ("Claude signed out", "AI not signed in"),
  ("plus Claude if you have signed in. Claude reads", "plus the AI if you have set it up. It reads"),
  ("and only if you have signed in to Claude", "and only if you have set it up"),
  ("Claude reads only the content", "The AI reads only the content"),
  ("test Claude and your calendar", "test the AI and your calendar"), ("calendar and Claude", "calendar and AI"),
  ("cheat sheet, Claude and update", "cheat sheet, AI and update"),
  ("tasks for Claude", "tasks for the AI"), ("task for Claude", "task for the AI"), ("requests to Claude", "requests to the AI"),
  ("asks Claude to", "asks the AI to"), ("gives Claude extra", "gives the AI extra"), ("suggestions from Claude", "suggestions from the AI"),
  ("need Claude", "need the AI"), ("Without Claude", "Without AI"), ("without Claude", "without AI"),
  ("plus Claude if you have signed in. Anthropic's terms apply to Claude.", "plus the AI if you have set it up. The AI provider's terms apply to it."),
  ("plus Claude if you have signed in. Anthropic&#x27;s terms apply to Claude.", "plus the AI if you have set it up. The AI provider&#x27;s terms apply to it."),
  ("Word and PowerPoint open in their program", "Office files open in their program"),
  ("“Accept everything except Musterstadt” or “Beispielhausen is Bavaria”", "“Accept everything except Probe Handel” or “Muster Logistik is in Bavaria”"),
  ("signal words like tender or funding call", "signal words like tender or contract award"),
  ("while Claude works", "while the AI works"), ("Claude app", "AI app"), ("Claude account", "AI account"),
 ],
}
NEUTRAL_REST = {"de": [(r"\bClaude Code\b", KEEP + " Code"), (r"(^|[.!?:;„>]\s*)Claude\b", r"\1Die KI"), (r"\bClaude\b", "die KI")],
                "en": [(r"\bClaude Code\b", KEEP + " Code"), (r"(^|[.!?:“>]\s*)Claude\b", r"\1The AI"), (r"\bClaude\b", "the AI")]}


def neutral(html, lang):
    for a, b in NEUTRAL[lang]:
        html = html.replace(a, b)
    for a, b in NEUTRAL_REST[lang]:
        html = re.sub(a, b, html)
    return html


# ---------------------------------------------------------------- Seiten


HOME = {
 "de": {
  "kicker": "Kostenlos · Open Source · für Windows und Mac",
  "h1": "Vorbereitet in jeden Termin. <span>Mit freiem Kopf.</span>",
  "lead": "Für alle, die viele Termine, Kunden und Projekte unter einen Hut bringen. work/place denkt einen Schritt voraus: Es bereitet deine Termine vor, behält deine Zusagen im Blick und sagt dir, woran du noch nicht gedacht hast. Du sprichst, work/place ordnet. Du entscheidest.",
  "cta2": "Film ansehen",
  "desk_eyebrow": "Alles auf einen Blick",
  "desk_h": "Ein Schreibtisch für jedes Projekt.",
  "desk_lead": "Dokumente, Präsentationen, Notizen, Gesprächsmitschriften, Termine, Kontakte und Verlauf an einem Ort. Die KI verbindet sie und zeigt dir den nächsten Schritt.",
  "desk_pts": ["Alles zum Projekt an einem Platz statt in vielen Programmen", "Diktat zum Projekt wird Mitschrift, Aufgaben und Zusagen", "Was seit deinem letzten Besuch neu ist, steht oben", "Notizen, PDF und Bilder direkt am Schreibtisch, alles andere mit einem Klick"],
  "mk_eyebrow": "Markt, Kunden, Netzwerke",
  "mk_h": "Markt und Kunden im Blick.",
  "mk_lead": "work/place liest deine News, erkennt Chancen und zeigt, welcher Kunde Aufmerksamkeit braucht. Dazu Ideen für Beiträge in beruflichen Netzwerken aus deiner eigenen Arbeit.",
  "mk_pts": ["Themen und News aus deinen eigenen Quellen, nach Region und Fachgebiet", "Ein Hinweis, wenn ein Thema wärmer wird, bevor es in deinen Notizen auftaucht", "Ein Punkt je Kunde zeigt Grün, Gelb oder Rot, aus Kontakt, Zusagen und Terminen", "Jeden Montag bis zu drei Beitrags-Ideen, du entscheidest und postest selbst"],
  "mk_cards": [("news", "Markt", "Lieferketten-Transparenz kommt in deinen News in den letzten zwei Wochen doppelt so oft vor wie davor."),
               ("warnung", "Kundenanalyse", "Beispiel Maschinenbau AG: eine Zusage seit drei Tagen offen."),
               ("stift", "Social Media", "Drei Beitrags-Ideen für diese Woche. Gepostet wird nie automatisch.")],
  "docs_eyebrow": "Dokumente und Vorlagen",
  "docs_h": "Dokumente in deinem Stil.",
  "docs_lead": "Alle Dokumente eines Projekts auf einen Blick. Neue Texte und Präsentationen entstehen mit deinen eigenen Vorlagen oder mit denen deines Kunden.",
  "docs_pts": ["Eigene Vorlagen oder die des Kunden, du wählst mit einem Klick", "Die besten früheren Dokumente gleicher Art dienen als Vorbild, ohne Inhalte anderer Kunden", "„Darauf aufbauen“ nimmt ein letztes Dokument als Grundlage", "Ergebnis als neue Datei, auf Wunsch zusätzlich als PDF"],
  "docs_ex_h": ["Textdokumente", "Präsentationen"],
  "docs_win_h": "Ändern, wie du es sagst.", "docs_win_p": "Ein Klick öffnet jedes Dokument im Editor, in einem eigenen Fenster. Sechs Ansichten zeigen eine Folie groß, zwei nebeneinander, alle auf einen Blick oder nur die Überschriften. Du zeigst auf eine Stelle, sagst, was sich ändern soll, und die KI ändert die Datei an ihrem Platz. Design und Layout bleiben, „Vorher und nachher“ zeigt beide Versionen nebeneinander. Werkzeuge zum Prüfen, Kürzen und Umwandeln klappen oben auf, auf Wunsch liest die KI das Dokument mit den Augen deiner Zielgruppe.",
  "docs_ex": [["Konzept Rahmenvertrag, 6 Seiten, eigene Vorlage", "Angebot für Probe Handel KG zum Onlineshop-Relaunch, auf Basis unseres letzten Angebots", "Protokoll des Workshops Datenplattform mit Aufgaben und Zusagen"],
              ["Präsentation für das Meeting, 10 Folien, Vorlage Muster Logistik GmbH", "Projektstand Datenplattform für den Vorstand", "Kick-off Rahmenvertrag mit Beispiel Maschinenbau AG, Zeitplan und Ansprechpartner"]],
  "gr_eyebrow": "Mit der Zeit klüger",
  "gr_h": "Je mehr du work/place gibst, desto mehr denkt es mit.",
  "gr_lead": "Am ersten Tag kennt work/place nur deinen Kalender und das, was schon in deinem Notizordner steht. Mit jeder eingesprochenen Notiz, jedem Gespräch, jedem Kontakt und jeder Anweisung lernt es deine Arbeit besser kennen. Die Hinweise werden dadurch nach und nach treffender.",
  "gr_steps": [("heute", "Ab dem ersten Tag", "Tagesplan, Kalender, Diktat und Spickzettel. Vorbereitungen nutzen, was schon in deinen Notizen steht."),
               ("woche", "Nach einigen Wochen", "Vorbereitungen greifen auf frühere Gespräche zurück. Die Kunden-Ampel kennt Kontakte und Zusagen. Neue Dokumente nehmen frühere als Vorbild."),
               ("radar", "Nach einigen Monaten", "Radar und Themen-Vorlauf zeigen, was wächst und was still wird. Hinweise wie „seit fünf Wochen kein Kontakt“ beruhen auf deinem Verlauf.")],
  "gr_tip_h": "So lernt work/place schneller",
  "gr_tips": ["Nach jedem Termin zwei, drei Sätze einsprechen", "Kunden und Ansprechpartner anlegen", "Mit „Merk dir: …“ eigene Regeln geben", "Vorlagen und gelungene Dokumente in den Projektordner legen", "Region, Themen und News-Quellen einrichten", "Vorhandene Notizen und Dokumente in den Notizordner übernehmen"],
  "ben_eyebrow": "Dein Nutzen", "ben_h": "Was work/place für dich tut.",
  "ben": [("heute", "Vorbereitet, ohne Zeit dafür zu suchen.", "work/place stellt vor jedem Termin zusammen, was du wissen musst. Der Tag zeigt freie Zeit und was hineinpasst.",
           ["Briefing jeden Morgen", "Vorbereitung vor jedem Termin", "Spickzettel immer im Vordergrund"]),
          ("eingang", "Du sprichst. work/place ordnet.", "Diktate, Gedanken und Dateien landen in der Inbox. Ein Knopf „Aufräumen“ liest alles, schreibt Notizen und legt es im passenden Projekt ab. Bei Unklarheit fragt work/place mit einem Vorschlag.",
           ["Einsprechen auf jeder Seite", "Spracherkennung auf deinem Rechner", "Auch vom Handy, verschlüsselt"]),
          ("kontakte", "Beziehungen, die nicht abreißen.", "Zu jedem Kunden siehst du letzte Gespräche, offene Zusagen und den nächsten Termin. Ein farbiger Punkt warnt früh.",
           ["Kunden-Frühwarnung Grün, Gelb, Rot", "„Der Faden“ zeigt den Verlauf", "Leere Felder ergänzt work/place aus öffentlichen Quellen"]),
          ("radar", "Chancen erkennen, solange sie offen sind.", "Das Radar zeigt, was wächst und was still wird. Ausschreibungen und neue Leitungen werden zu Vorschlägen, mit dem Kontakt, der helfen kann.",
           ["Hinweise in Ampelfarben, Rot zuerst", "Themen-Vorlauf aus deinen News", "Analyse auf Zuruf, gesprochen oder getippt"]),
          ("woche", "Eine Woche, die aufgeht.", "Große Termine bekommen Vorbereitungszeit, knappe Fristen einen Vorschlag für Schreibzeit. Erst dein Ja trägt etwas ein.",
           ["Kapazitätswarnung", "Vorbereitung großer Termine eingeplant", "Energiekurve des Tages"]),
          ("look", "So, wie es zu dir passt.", "Aussehen, Sprache und Rhythmus stellst du selbst ein. work/place passt sich deiner Arbeitsweise an.",
           ["Neun Hintergrundbilder oder ein eigenes Foto, acht Symbolsätze, hell oder dunkel", "Gezeichneter Avatar oder eigenes Foto", "Deutsch oder Englisch, Arbeitszeiten, Routinen und Erinnerungen"])],
  "ctl_eyebrow": "Du behältst die Kontrolle", "ctl_h": "work/place schlägt vor. Die Entscheidung bleibt bei dir.",
  "ctl_lead": "work/place schlägt vor, du entscheidest. Deine Notizen bleiben auf deinem Rechner.",
  "mid_cta_h": "Bereit, vorbereitet zu sein?", "mid_cta_p": "Kostenlos herunterladen, Installieren.cmd starten, der Assistent richtet alles ein.", "need": "Du brauchst Windows 10 oder 11 und Obsidian (kostenlos). Für Vorbereitungen, Briefings und Dokumente zusätzlich Claude Desktop mit Claude Code.", "micro": "Für Windows 10 und 11, Mac als Vorschau · ohne Konto · deine Notizen bleiben auf deinem Rechner", "dl": "Kostenlos herunterladen", "star": "Gefällt dir work/place? Ein Stern auf GitHub hilft anderen, es zu finden.",
  "close": "Du sprichst. work/place ordnet. Du entscheidest.",
 },
 "en": {
  "kicker": "Free · Open source · for Windows and Mac",
  "h1": "Walk into every meeting prepared. <span>With a clear head.</span>",
  "lead": "For everyone juggling lots of meetings, clients and projects. work/place thinks one step ahead: it prepares your meetings, keeps track of your commitments and tells you what you haven't thought of yet. You speak, work/place sorts. You decide.",
  "cta2": "Watch the film",
  "desk_eyebrow": "Everything at a glance",
  "desk_h": "A desk for every project.",
  "desk_lead": "Documents, presentations, notes, conversation transcripts, meetings, contacts and history in one place. The AI connects them and shows you the next step.",
  "desk_pts": ["Everything for the project in one place instead of many programs", "Dictation for the project becomes a transcript, tasks and commitments", "What is new since your last visit sits at the top", "Notes, PDFs and images right at the desk, everything else one click away"],
  "mk_eyebrow": "Market, clients, networks",
  "mk_h": "Market and clients in view.",
  "mk_lead": "work/place reads your news, spots opportunities and shows which client needs attention. Plus ideas for posts in professional networks, drawn from your own work.",
  "mk_pts": ["Topics and news from your own sources, by region and field", "A hint when a topic heats up, before it shows up in your notes", "One dot per client shows green, yellow or red, from contact, commitments and meetings", "Every Monday up to three post ideas, you decide and post yourself"],
  "mk_cards": [("news", "Market", "Supply chain transparency appears in your news twice as often in the last two weeks as before."),
               ("warnung", "Client analysis", "Beispiel Maschinenbau AG: one commitment open for three days."),
               ("stift", "Social media", "Three post ideas for this week. Nothing is ever posted automatically.")],
  "docs_eyebrow": "Documents and templates",
  "docs_h": "Documents in your style.",
  "docs_lead": "All of a project's documents at a glance. New texts and presentations are created with your own templates or with your client's.",
  "docs_pts": ["Your own templates or your client's, chosen with one click", "Your best earlier documents of the same kind serve as a model, without content from other clients", "One click builds on a recent document", "Result as a new file, also as PDF on request"],
  "docs_ex_h": ["Text documents", "Presentations"],
  "docs_win_h": "Change it the way you say it.", "docs_win_p": "One click opens any document in the editor, in its own window. Six views show one slide large, two side by side, everything at a glance or just the headings. You point to a spot, say what should change, and the AI edits the file in place. Design and layout stay, and “Before and after” shows both versions side by side. Tools for checking, shortening and converting open from the bar at the top, and on request the AI reads the document through the eyes of your audience.",
  "docs_ex": [["Framework contract concept, 6 pages, own template", "Offer for Probe Handel KG on the online shop relaunch, based on our last offer", "Minutes of the data platform workshop with tasks and commitments"],
              ["Presentation for the meeting, 10 slides, Muster Logistik GmbH template", "Data platform status for the board", "Framework contract kick-off with Beispiel Maschinenbau AG, timeline and contacts"]],
  "gr_eyebrow": "Smarter over time",
  "gr_h": "The more you give work/place, the more it thinks ahead.",
  "gr_lead": "On day one work/place only knows your calendar and what is already in your notes folder. With every dictated note, every conversation, every contact and every instruction it gets to know your work better. Its hints become more accurate step by step.",
  "gr_steps": [("heute", "From day one", "Day plan, calendar, dictation and cheat sheet. Preparations use what is already in your notes."),
               ("woche", "After a few weeks", "Preparations draw on earlier conversations. The client early warning knows contacts and commitments. New documents use earlier ones as a model."),
               ("radar", "After a few months", "The radar and topic lead time show what is growing and what is going quiet. Hints such as “no contact for five weeks” are based on your history.")],
  "gr_tip_h": "How work/place learns faster",
  "gr_tips": ["Dictate two or three sentences after every meeting", "Add clients and contacts", "Give your own rules with “Remember: …”", "Put templates and good documents in the project folder", "Set up region, topics and news sources", "Move existing notes and documents into your notes folder"],
  "ben_eyebrow": "Your benefit", "ben_h": "What work/place does for you.",
  "ben": [("heute", "Prepared, without hunting for time.", "Before every meeting work/place gathers what you need to know. Your day shows free time and what fits into it.",
           ["Briefing every morning", "Preparation before every meeting", "Cheat sheet always on top"]),
          ("eingang", "You speak. work/place sorts.", "Dictations, thoughts and files land in the inbox. One “Tidy up” button reads everything, writes notes and files it in the matching project. If something is unclear, work/place asks with a suggestion.",
           ["Dictate on every page", "Speech recognition on your computer", "From your phone too, encrypted"]),
          ("kontakte", "Relationships that don't fade.", "For every client you see recent conversations, open commitments and the next meeting. A coloured dot warns early.",
           ["Client early warning green, yellow, red", "“The thread” shows the history", "work/place fills empty fields from public sources"]),
          ("radar", "Spot opportunities while they're open.", "The radar shows what is growing and what is going quiet. Tenders and new leadership become suggestions, with the contact who can help.",
           ["Hints in traffic-light colours, red first", "Topic lead time from your news", "Analysis on demand, spoken or typed"]),
          ("woche", "A week that works out.", "Big meetings get preparation time, tight deadlines a suggestion for writing time. Nothing is booked without your yes.",
           ["Capacity warning", "Preparation for big meetings planned in", "Energy curve of the day"]),
          ("look", "Made to suit you.", "You set the look, language and rhythm yourself. work/place adapts to the way you work.",
           ["Nine background pictures or your own photo, eight symbol sets, light or dark", "Drawn avatar or your own photo", "German or English, working hours, routines and reminders"])],
  "ctl_eyebrow": "You stay in control", "ctl_h": "work/place suggests. The decision stays with you.",
  "ctl_lead": "work/place suggests, you decide. Your notes stay on your computer.",
  "mid_cta_h": "Ready to be prepared?", "mid_cta_p": "Download for free, run Installieren.cmd, the assistant sets everything up.", "need": "You need Windows 10 or 11 and Obsidian (free). For preparations, briefings and documents also Claude Desktop with Claude Code.", "micro": "For Windows 10 and 11, Mac as a preview · no account · your notes stay on your computer", "dl": "Download for free", "star": "Like work/place? A star on GitHub helps others find it.",
  "close": "You speak. work/place sorts. You decide.",
 },
}


def wirkung(lang, path, w, n):
    """Ein Abschnitt der Startseite: Wirkung, Ausgangslage und die Funktionen, die dafür sorgen."""
    S = start.S[lang]
    fx = "".join('<li class="rv"><a href="%s"><b>%s</b><span>%s</span></a></li>' % (rel(path, hb_path(lang, c)), E(h), E(t)) for h, t, c in w["fx"])
    k = len(w["fx"])     # Spalten so gewählt, dass die Reihen möglichst voll werden
    sp = 5 if k % 5 == 0 else 4 if k % 4 == 0 or k == 7 else 3
    note = '<p class="wn">%s</p>' % E(w["n"]) if w.get("n") else ""
    return f"""<section class="wk{' alt' if n % 2 == 0 else ''}" id="{w['id']}"><div class="wrap"><div class="wkk{' rev' if n % 2 else ''}">
 <div class="txt rv"><div class="wke">{pk(w['i'])}{E(w['k'])}</div><h2>{E(w['h'])}</h2>
  <div class="vn"><p class="vor"><b>{E(S['w_before'])}</b>{E(w['b'])}</p><p class="nun"><b>{E(S['w_now'])}</b>{E(w['p'])}</p></div></div>
 <div class="rv">{pictures(lang, path, w["id"])}</div></div>
 <ul class="fxg s{sp}">{fx}</ul>{note}</div></section>
"""


def page_home(lang):
    T, H, S = TXT[lang], HOME[lang], start.S[lang]
    path, other = PAGES["home"][0 if lang == "de" else 1], PAGES["home"][1 if lang == "de" else 0]
    f1, f2 = T["fl1"], T["fl2"]
    status = json.dumps(T["status"], ensure_ascii=False)
    hb = lambda c: rel(path, hb_path(lang, c))
    tiles = "".join(f'<a class="wt rv" href="#{w["id"]}">{pk(w["i"])}<span><b>{E(w["k"])}</b><small>{E(" · ".join(f[0] for f in w["fx"][:3]))}</small></span></a>' for w in S["wirk"])
    wirk = [wirkung(lang, path, w, n) for n, w in enumerate(S["wirk"])]
    trust = "".join(f'<div class="card rv"><div class="ico">{pk(i)}</div><h3>{E(h)}</h3><p>{E(x)}</p></div>' for i, h, x in S["tr"])
    trm = " · ".join(f'<a href="{link(lang, path, k)}">{E(t)}</a>' for k, t in S["tr_more"])
    faq = "".join(f"<details><summary>{E(q)}</summary><p>{E(a)}</p></details>" for q, a in T["faq"])
    dl = f'<a class="btn p big" href="{link(lang, path, "download")}">{dl_icon()}{E(H["dl"])}</a>'
    body = f"""
<section class="stagehero anim"><div class="glow"></div><div class="wrap">
 <div class="text">
  <div class="kicker">{E(H['kicker'])} <b>{E(T['kicker_v'])}</b></div>
  <h1>{H['h1']}</h1>
  <p class="lead">{E(S['lead'])}</p>
  <div class="cta">{dl}<a class="btn s ghost" href="#filme"><span class="pl"></span>{E(H['cta2'])}</a></div>
  <p class="micro">{E(H['micro'])}</p>
 </div>
 <div class="stage tilt">
  <div class="win"><div class="bar"><i></i><i></i><i></i><span>work/place</span></div>{img(lang, path, 'heute', T['feats'][0][1], cls='', zoom=False, lazy=False)}</div>
  <div class="float f1"><div class="tag">{pk('idee', 'pk-s')} {E(f1[0])}</div><b>{E(f1[1])}</b>{E(f1[2])}</div>
  <div class="float f2 acc"><div class="tag">{pk('claude', 'pk-s')} {E(f2[0])}</div><b>{E(f2[1])}</b>{E(f2[2])}<div class="row"><span class="chip go">✓ {E(f2[3])}</span><span class="chip" style="background:#f1f4f9;color:var(--mut)">{E(f2[4])}</span></div></div>
  <div class="float f3"><div class="status" data-status='{E(status)}'>{mark()}<span class="dot"></span><span class="t">{E(T['status'][0][1])}</span></div></div>
 </div>
</div></section>

<section class="wirkung"><div class="wrap">
 <div class="head rv"><div class="eyebrow">{E(S['w_eyebrow'])}</div><h2>{E(S['w_h'])}</h2></div>
 <div class="wts">{tiles}</div>
</div></section>
{"".join(wirk[:4])}
<section class="dark" id="filme"><div class="wrap">
 <div class="head rv"><div class="eyebrow">{E(T['film_eyebrow'])}</div><h2>{E(T['film_h'])}</h2></div>
 <div class="films">{films(lang, path)}</div>
</div></section>

{"".join(wirk[4:])}
<section class="allfx"><div class="wrap"><a class="btn s" href="{link(lang, path, 'features')}">{E(S['w_all'])} →</a></div></section>

<section class="grow"><div class="wrap">
 <div class="head rv"><div class="eyebrow">{E(H['gr_eyebrow'])}</div><h2>{E(H['gr_h'])}</h2><p>{E(H['gr_lead'])}</p></div>
 <div class="dex dex3 grs">{''.join('<div class="dexc rv"><h3>%s %s</h3><p>%s</p></div>' % (pk(ic), E(hh), E(x)) for ic, hh, x in H['gr_steps'])}</div>
 <p class="rv" style="margin-top:22px"><a href="{hb('lernen')}">{E(H['gr_tip_h'])} →</a></p>
</div></section>

<section class="alt"><div class="wrap">
 <div class="head rv"><div class="eyebrow">{E(S['tr_eyebrow'])}</div><h2>{E(S['tr_h'])}</h2></div>
 <div class="grid3">{trust}</div>
 <p class="rv" style="margin-top:22px">{trm}</p>
</div></section>

<section><div class="wrap" style="max-width:860px">
 <div id="fragen" class="rv"><h2 style="font-size:clamp(26px,3vw,36px)">{E(T['faq_h'])}</h2>{faq}</div>
</div></section>

<section class="finale"><div class="glow"></div><div class="wrap rv">{mark('mk big')}<h2>{E(H['close'])}</h2>
 <div class="cta" style="justify-content:center">{dl}</div><p class="micro">{E(H['micro'])}</p>
 <p class="micro"><a href="{link(lang, path, 'install')}" style="color:inherit">{E(T['nav'][2][1])} →</a></p></div></section>
"""
    return path, layout(lang, path, other, T["title_home"], body, cur="home")


SIGN_STATES = [("#ffd43b", 0), ("#e03131", 1), ("#7c3aed", 2), ("#f08c00", 3), ("#2f9e44", 4), ("#fab005", 5),
               ("#ffffff", 6), ("#1c7ed6", 7), ("#d0d7e6", 8), ("#868e96", 9)]


def sign_svg(head, size=64):
    """Zeichen aus website/assets/img/zeichen.svg, Kopf in der Farbe eines Zustands."""
    src = (HERE / "assets" / "img" / "zeichen.svg").read_text(encoding="utf-8")
    src = src.replace('<title>work/place</title>', "").replace('role="img" aria-label="work/place"', 'aria-hidden="true" width="%d" height="%d"' % (size, size))
    edge = ' stroke="#3b5bdb" stroke-width="1.2"' if head == "#ffffff" else ""
    return src.replace('fill="#ffd43b"', 'fill="%s"%s' % (head, edge))


def sign_block(T):
    names = T["sign_states"]
    cells = "".join('<div style="text-align:center">%s<div style="font-size:13px;color:var(--mut);margin-top:6px">%s</div></div>'
                    % (sign_svg(c, 64), E(names[i])) for c, i in SIGN_STATES[1:])
    return f"""<section id="zeichen"><div class="wrap" style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:48px;align-items:center">
 <div class="rv"><div class="eyebrow">{E(T['sign_eyebrow'])}</div><h2>{E(T['sign_h'])}</h2><p style="color:var(--mut);font-size:17px">{E(T['sign_p'])}</p><p style="color:var(--mut)">{E(T['sign_p2'])}</p></div>
 <div class="rv"><div style="text-align:center;margin-bottom:28px">{sign_svg("#ffd43b", 168)}<div style="font-size:13px;color:var(--mut);margin-top:6px">{E(names[0])}</div></div>
  <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(92px,1fr));gap:18px 12px">{cells}</div></div>
</div></section>"""


def page_features(lang):
    T = TXT[lang]
    path, other = PAGES["features"][0 if lang == "de" else 1], PAGES["features"][1 if lang == "de" else 0]
    ch = chapters(lang)
    auto = next(c for c in ch if c["id"] == "automatik")
    aw, up = (next(c for c in ch if c["id"] == i) for i in ("arbeitsweise", "updates"))
    cards = "".join(f'<a class="card rv" href="{rel(path, hb_path(lang, c["id"]))}"><div class="ico">{pk(chap_icon(c))}</div><h3>{E(c["t"])}</h3><p>{E(c["w"])}</p></a>'
                    for c in ch if c["id"] not in ("automatik", "tasten", "arbeitsweise", "updates") and not c.get("st"))
    other_cards = "".join(f'<div class="card rv"><h3 style="margin-top:0">{E(h)}</h3><p>{E(p)}</p></div>' for h, p in T["fx_other"])
    inno = "".join(f'<div class="card rv"><div class="ico">{pk(i)}</div><h3>{E(h)}</h3><p>{E(p)}</p><div class="ex">{E(ex)}</div></div>' for i, h, p, ex in T["inno"])
    H, S = HOME[lang], start.S[lang]
    jump = " ".join(f'<a href="#{a}">{pk(FX_ICON[a])}{E(x)}</a>' for a, x in S["fx_jump"])
    ul = lambda xs: "<ul>%s</ul>" % "".join("<li>%s</li>" % E(x) for x in xs)
    b0 = H["ben"][0]
    q = (lambda x: "„%s“" % x) if lang == "de" else (lambda x: "“%s”" % x)
    details = f"""<section id="vorbereitet"><div class="wrap">
 <div class="feat"><div class="txt rv"><div class="eyebrow">{E(S['wirk'][0]['k'])}</div><h2>{E(b0[1])}</h2><p class="bp">{E(b0[2])}</p>{ul(b0[3] + S['sp_pts'][:2])}</div><div class="rv">{pictures(lang, path, 'vorbereitet')}</div></div>
</div></section>
<section class="alt" id="schreibtisch"><div class="wrap">
 <div class="feat rev"><div class="txt rv"><div class="eyebrow">{E(H['desk_eyebrow'])}</div><h2>{E(H['desk_h'])}</h2><p class="bp">{E(H['desk_lead'])}</p>{ul(H['desk_pts'])}</div><div class="rv">{pictures(lang, path, 'schreibtisch')}</div></div>
</div></section>
<section id="dokumente"><div class="wrap">
 <div class="feat"><div class="txt rv"><div class="eyebrow">{E(H['docs_eyebrow'])}</div><h2>{E(H['docs_h'])}</h2><p class="bp">{E(H['docs_lead'])}</p>{ul(H['docs_pts'])}</div><div class="rv">{pictures(lang, path, 'dokumente')}</div></div>
 <div class="dex">{''.join('<div class="dexc rv"><h3>%s %s</h3>%s</div>' % (pk(ic), E(hh), ''.join('<p>%s</p>' % E(q(x)) for x in xs)) for ic, hh, xs in zip(("dokumente", "praesentation"), H['docs_ex_h'], H['docs_ex']))}</div>
 <div class="feat rev" style="margin-top:56px"><div class="txt rv"><h2 style="font-size:clamp(26px,3vw,36px)">{E(H['docs_win_h'])}</h2><p class="bp">{E(H['docs_win_p'])}</p></div><div class="rv">{pictures(lang, path, 'editor')}</div></div>
</div></section>
{wirkung(lang, path, next(w for w in S["wirk"] if w["id"] == "unterwegs"), 2)}<section id="markt"><div class="wrap">
 <div class="feat rev"><div class="txt rv"><div class="eyebrow">{E(H['mk_eyebrow'])}</div><h2>{E(H['mk_h'])}</h2><p class="bp">{E(H['mk_lead'])}</p>{ul(H['mk_pts'])}</div><div class="rv">{pictures(lang, path, 'radar')}</div></div>
 <div class="dex dex3">{''.join('<div class="dexc rv"><h3>%s %s</h3><p>%s</p></div>' % (pk(ic), E(hh), E(x)) for ic, hh, x in H['mk_cards'])}</div>
</div></section>"""
    body = f"""
<section class="hero" style="padding:44px 0 56px"><div class="wrap" style="gap:24px"><div class="text">
 <div class="eyebrow">{E(T['title_features'])}</div><h1 style="font-size:clamp(34px,4.4vw,54px)">{E(T['fx_h'])}</h1><p class="lead" style="margin:0">{E(T['fx_lead'])}</p>
</div>
 <div class="fxtop"><div class="fxfilm" id="film">{films(lang, path, (1,))}</div><nav class="fxjump" aria-label="{E(T['title_features'])}">{jump}</nav></div>
</div></section>
{details}
<section class="alt" id="hintergrund"><div class="wrap">
 <div class="head rv"><div class="eyebrow">{E(T['p_eyebrow'])}</div><h2>{E(T['fx_auto_h'])}</h2><p>{E(T['fx_auto_p'])}</p></div>
 <div class="rv">{handbuch.tag(auto['tag'], T['day_h'])}</div>
 {gruppen(lang, path, auto, True)}
 <p class="rv"><a href="{rel(path, hb_path(lang, 'automatik'))}">{E(T['fx_more'])} →</a></p>
</div></section>
<section id="arbeitsweise"><div class="wrap">
 <div class="head rv"><div class="eyebrow">{E(T['aw_eyebrow'])}</div><h2>{E(aw['t'])}</h2><p>{E(aw['w'])}</p></div>
 <div class="rv">{handbuch.schaubild(aw['gr'], pk)}</div>
 <div class="hbaw rv"><div><h3>{E(T['aw_md_h'])}</h3><p>{E(T['aw_md_p'])}</p>{handbuch.markdown(aw['md'])}</div>
  <div>{handbuch.einzeln(T['aw_fragen'])}</div></div>
 <p class="rv" style="margin-top:22px"><a href="{link(lang, path, 'data')}">{E(T['aw_data'])} →</a> &nbsp; <a href="{rel(path, hb_path(lang, 'arbeitsweise'))}">{E(T['aw_more'])} →</a></p>
</div></section>
<section class="alt" id="updates"><div class="wrap">
 <div class="feat"><div class="txt rv"><div class="eyebrow">{E(up['t'])}</div><h2>{E(T['up_h'])}</h2><p class="bp">{E(up['w'])}</p><ul>{"".join("<li>%s</li>" % handbuch.zeile(x) for x in up['s'][:2])}</ul>{handbuch.einzeln([(*x.split(": ", 1)[:1], "", x.split(": ", 1)[1]) for x in up['s'][2:]])}
  <p style="margin-top:18px"><a href="{link(lang, path, 'download')}">{E(T['up_dl'])} →</a></p></div><div class="rv">{handbuch.menue(up['mn'], mark())}</div></div>
</div></section>
<section style="padding-top:40px"><div class="wrap">
 <div class="head rv"><div class="eyebrow">{E(T['i_eyebrow'])}</div><h2>{E(T['i_h'])}</h2></div>
 <div class="grid4 inno5">{inno}</div>
</div></section>
<section class="alt"><div class="wrap">
 <div class="head rv" id="bereiche"><h2>{E(T['fx_areas_h'])}</h2></div>
 <div class="grid3">{cards}</div>
</div></section>
<style>@media (max-width:900px){{section .wrap[style]{{grid-template-columns:1fr!important}}}}</style>
{sign_block(T)}
<section class="alt"><div class="wrap"><div class="head rv"><h2>{E(T['fx_other_h'])}</h2></div><div class="grid4">{other_cards}</div></div></section>
"""
    return path, layout(lang, path, other, T["title_features"], body, cur="features")


def page_download(lang):
    T = TXT[lang]
    path, other = PAGES["download"][0 if lang == "de" else 1], PAGES["download"][1 if lang == "de" else 0]
    steps = "".join(f"<li><b>{E(h)}</b>{p}</li>" for h, p in T["d_steps"])
    req = "".join(f"<tr><td><b>{E(h)}</b></td><td>{E(p)}</td></tr>" for h, p in T["d_req"])
    where = "".join(f"<tr><td>{E(h)}</td><td>{p}</td></tr>" for h, p in T["d_where"])
    body = f"""
<section class="hero" style="padding-bottom:56px"><div class="wrap"><div class="text">
 <div class="kicker">Open Source <b>{E(T['d_ver'])}</b></div>
 <h1 style="font-size:clamp(34px,4.4vw,54px)">{E(T['d_h'])}</h1><p class="lead">{E(T['d_lead'])}</p>
 <div class="cta"><a class="btn p" href="{DOWNLOAD_URL}">{dl_icon()}{E(T['d_btn'])}</a><a class="btn s" href="{REPO_URL}">{gh_icon()}GitHub</a></div>
</div></div></section>
<section style="padding-top:48px"><div class="wrap dl">
 <div class="rv"><h2 style="font-size:30px">{E(T['d_steps_h'])}</h2><ol class="steps">{steps}</ol><p><a class="btn s" href="{link(lang, path, 'install')}">{E(T['d_inst'])}</a></p><p class="note blue">{T['d_cc']}</p></div>
 <div class="rv" id="voraussetzungen"><h2 style="font-size:30px">{E(T['d_req_h'])}</h2><table class="tbl"><tbody>{req}</tbody></table></div>
</div></section>
<section style="padding-top:0" id="mac"><div class="wrap dl">
 <div class="rv"><h2 style="font-size:30px">{E(T['d_mac_h'])}</h2><ol class="steps">{"".join(f"<li><b>{E(h)}</b>{p}</li>" for h, p in T["d_mac"])}</ol></div>
 <div class="rv"><p class="note blue" style="margin-top:58px">{E(T['d_mac_note'])}</p></div>
</div></section>
<section class="alt"><div class="wrap dl">
 <div class="rv"><h2 style="font-size:30px">{E(T['d_where_h'])}</h2><table class="tbl"><tbody>{where}</tbody></table></div>
 <div class="rv"><h2 style="font-size:30px">{E(T['d_upd_h'])}</h2><p>{T['d_upd']}</p></div>
</div></section>
<section id="gewaehr"><div class="wrap" style="max-width:820px"><div class="rv legal">
 <h2 style="font-size:30px">{E(T['d_terms_h'])}</h2><p>{recht.kurz(lang)}</p>
 <p><a href="{rel(path, PAGES['imprint'][0 if lang == 'de' else 1])}#rechtliches">{E(T['d_terms_more'])}</a></p>
</div></div></section>
"""
    return path, layout(lang, path, other, T["title_download"], body, cur="download")


def kurz(c):
    """In Listen unter der Überschrift „Einstellungen“ genügt der Name des Bereichs."""
    return re.sub("^(Einstellungen|Settings) › ", "", c["t"])


def gruppen(lang, path, c, feat=False):
    """„Was im Hintergrund läuft“: je Gruppe ein Satz und ein Bild, die Einzelheiten zum Aufklappen."""
    out = ""
    for n, (t, i, w, im, L) in enumerate(c["g"]):
        bild = img(lang, path, im, t) if im and (HERE / "bilder" / lang / (im + ".jpg")).exists() else ""
        kopf = '<h3>%s<i>%d</i>%s</h3><p>%s</p>' % (pk(handbuch.IK.get(i, i)), n + 1, E(t), E(w))
        if feat:
            out += '<div class="feat hbg%s"><div class="txt rv">%s%s</div><div class="rv">%s</div></div>' % (" rev" if n % 2 else "", kopf, handbuch.einzeln(L), bild)
        else:
            out += '<section class="hbg">%s%s%s</section>' % (kopf, bild, handbuch.einzeln(L))
    return out


def hb_nav(lang, path, ch, cur):
    T = TXT[lang]
    byid = {c["id"]: c for c in ch}
    out = []
    for g, ids in HB_GROUPS:
        items = [byid[i] for i in ids if i in byid]
        out.append("<h4>%s</h4>" % E(tr(lang, dict((k, t) for k, t, _ in HB_GRP)[g])) + "".join(
            '<a href="%s"%s>%s%s</a>' % (rel(path, hb_path(lang, c["id"])), ' class="on" aria-current="page"' if c["id"] == cur else "", pk(chap_icon(c)), E(kurz(c))) for c in items))
    return ('<div class="hbside"><button type="button" class="btn s hbmob" aria-expanded="false" aria-controls="hbnav">%s</button>'
            '<nav class="hbnav" id="hbnav" aria-label="%s">%s</nav></div>') % (E(T["m_all"]), E(T["m_h"]), "".join(out))


def page_manual(lang):
    T = TXT[lang]
    ch = chapters(lang)
    res = []
    path, other = PAGES["manual"][0 if lang == "de" else 1], PAGES["manual"][1 if lang == "de" else 0]
    jump = " ".join(f'<a class="btn s" href="#g-{g}">{E(tr(lang, t))}</a>' for g, t, _ in HB_GRP)
    cards = ""
    for g, ids in HB_GROUPS:
        cs = [c for c in ch if c["id"] in ids]
        cards += f'<h2 id="g-{g}" style="font-size:22px;margin:34px 0 14px">{E(tr(lang, dict((k, t) for k, t, _ in HB_GRP)[g]))}</h2><div class="grid3">' + "".join(
            f'<a class="card" href="{rel(path, hb_path(lang, c["id"]))}"><div class="ico">{pk(chap_icon(c))}</div><h3>{E(kurz(c))}</h3><p>{E(c["w"])}</p></a>' for c in cs) + "</div>"
    body = f"""<div class="wrap" style="padding:56px 24px 90px"><div class="eyebrow">{E(T['m_h'])}</div><h1 style="font-size:clamp(34px,4.4vw,54px)">{E(T['m_h'])}</h1><p class="lead">{E(T['m_lead'])}</p><p class="cta" style="gap:10px">{jump}</p>{cards}</div>"""
    res.append((path, layout(lang, path, other, T["title_manual"], body, cur="manual")))
    for n, c in enumerate(ch):
        path = hb_path(lang, c["id"])
        other = hb_path("en" if lang == "de" else "de", c["id"])
        shot = ""
        if c["img"] and (HERE / "bilder" / lang / (c["img"] + ".jpg")).exists():
            shot = '<figure style="margin:0">%s<figcaption>%s</figcaption></figure>' % (img(lang, path, c["img"], c["t"]), E(T["shot_cap"]))
        teil = (handbuch.schaubild(c["gr"], pk) if c.get("gr") else "") + (handbuch.menue(c["mn"], mark()) if c.get("mn") else "") + shot
        if c.get("g"):
            teil += handbuch.tag(c["tag"], T["day_h"]) + gruppen(lang, path, c) + "<p>%s</p>" % E(c["s"][0])
        else:
            teil += '<h2>%s</h2><ul class="so%s">%s</ul>' % (E(T["each"] if c.get("st") else T["how"]), " hbe" if c.get("st") else "", "".join("<li>%s</li>" % handbuch.zeile(s, c.get("st")) for s in c["s"]))
        teil += handbuch.markdown(c["md"]) if c.get("md") else ""
        prev, nxt = ch[n - 1] if n else None, ch[n + 1] if n + 1 < len(ch) else None
        pn = '<div class="pn"><span>%s</span><span style="text-align:right">%s</span></div>' % (
            '<a href="%s"><small>← %s</small>%s</a>' % (rel(path, hb_path(lang, prev["id"])), E(T["prev"]), E(prev["t"])) if prev else "",
            '<a href="%s"><small>%s →</small>%s</a>' % (rel(path, hb_path(lang, nxt["id"])), E(T["next"]), E(nxt["t"])) if nxt else "")
        body = f"""<div class="wrap hb">{hb_nav(lang, path, ch, c['id'])}
<article class="hbx"><div class="crumb"><a href="{link(lang, path, 'manual')}">{E(T['m_h'])}</a> › {E(c['t'])}</div>
<h1>{pk(chap_icon(c))}{E(c['t'])}</h1><p class="w">{E(c['w'])}</p>{teil}
{('<h2>%s</h2><p>%s</p>' % (E(T['good'] if c.get('st') or c.get('gr') or c.get('mn') else T['vault']), E(c['v']))) if c['v'] else ''}
<p class="note blue" style="margin-top:26px">{E(T['rule'])}</p>{pn}</article></div>"""
        res.append((path, layout(lang, path, other, "%s · %s" % (c["t"], T["m_h"]), body, cur="manual", desc=c["w"])))
    return res


def page_legal(lang, key):
    T = TXT[lang]
    path, other = PAGES[key][0 if lang == "de" else 1], PAGES[key][1 if lang == "de" else 0]
    t = T["title_" + key]
    import recht
    inner = recht.imprint(lang, REPO_URL) if key == "imprint" else recht.privacy(lang, REPO_URL)
    body = f'<div class="wrap legal" style="padding:56px 24px 90px;max-width:820px"><h1 style="font-size:44px">{E(t)}</h1>{inner}</div>'
    return path, layout(lang, path, other, t, body)


# Die Website zeigt die Änderungen ab der Version, in der die App keine fremden Produkte mehr nennt.
# Ältere Einträge stehen vollständig in LIESMICH.md auf GitHub.
CHG_FROM = (2, 0, 52)
CHG_NEUTRAL = [
    ("Word-, Excel-, PowerPoint- und LibreOffice-Dateien, die du", "Textdokumente, Tabellen und Präsentationen, die du"),
    ("aus dem Adressbuch von iPhone oder Outlook", "aus dem Adressbuch von Smartphone oder Mailprogramm"), ("vCard-Dateien (.vcf) vom iPhone und CSV-Dateien aus Outlook", "vCard-Dateien (.vcf) vom Smartphone und CSV-Dateien aus dem Mailprogramm"),
    ("mit Schritten für Outlook, Google, Apple und Nextcloud, im", "mit Schritten für die verbreiteten Kalenderprogramme, im"),
    ("Wer in Outlook den HTML-Link statt des ICS-Links kopiert oder in Nextcloud den Link zur Ansicht, bekommt ihn", "Wer den Link zur Ansicht statt des Kalender-Links kopiert, bekommt ihn bei einigen Anbietern"),
    ("Word, Excel, PowerPoint, PDF, Markdown und Text", "Dokumente, Tabellen, Präsentationen, PDF und Text"),
    ("**Suche in Google News** auf Wunsch:", "**Nachrichtensuche** auf Wunsch:"), ("deiner Region an Google, aber", "deiner Region an den Suchdienst, aber"),
    ("LinkedIn, Mastodon und Bluesky lassen sich", "Drei soziale Netzwerke lassen sich"), ("mit zu LinkedIn, Mastodon und Bluesky", "mit in die verbundenen Netzwerke"), (" X wird nicht unterstützt.", ""),
    ("Hinweis zu LinkedIn:** Die Verbindung geht nicht direkt mit dem privaten LinkedIn-Konto, sondern nur über eine selbst angelegte App bei LinkedIn Developers.", "Hinweis zum beruflichen Netzwerk:** Die Verbindung braucht eine selbst angelegte App im Entwicklerbereich des Netzwerks, das private Konto allein genügt nicht."),
    ("in Obsidian", "im Vault"), ("LinkedIn-Impressionen je Woche aus der Excel-Statistik", "Impressionen je Woche aus der Statistik-Tabelle"),
    ("gleicht dein Adressbuch in der Nextcloud ab", "gleicht das Adressbuch in deiner eigenen Cloud ab"), ("die Adresse deiner Nextcloud ein", "die Adresse deiner Cloud ein"), ("löscht es dort und in der Nextcloud", "löscht es dort und in deiner Cloud"),
    ("**iPhone:** Trägst du die Nextcloud auf dem iPhone als Account", "**Smartphone:** Trägst du deine Cloud auf dem Smartphone als Account"),
    ("Endet die LinkedIn-Anmeldung bald", "Endet eine Anmeldung bald"),
    ("an einen neuen LinkedIn-Export, weil LinkedIn keine Schnittstelle anbietet", "an einen neuen Datenexport aus deinem beruflichen Netzwerk, weil es dafür keine Schnittstelle gibt"),
    ("LinkedIn-Datenexport", "Datenexport aus dem beruflichen Netzwerk"), ("LinkedIn-Export", "Netzwerk-Export"),
    ("LinkedIn-Beiträge", "Beiträge in beruflichen Netzwerken"), ("LinkedIn", "berufliches Netzwerk"),
    ("als Word-Datei", "als Dokument"), ("Änderung als Word und", "Änderung als Textdokument und"),
]
CHG_WARN = re.compile(r"\b(Obsidian|Anthropic|LinkedIn|Nextcloud|Outlook|PowerPoint|Word|Excel|Google|Teams|OneDrive|Dropbox|Whisper|OpenStreetMap)\b")


CHG_EN = [("Word, Excel, PowerPoint and LibreOffice files that you", "Text documents, spreadsheets and presentations that you"),
          ("address book of your iPhone or Outlook", "address book of your smartphone or mail program"), ("(.vcf) from the iPhone and CSV files from Outlook", "(.vcf) from the smartphone and CSV files from the mail program"),
          ("syncs with your address book in Nextcloud", "syncs with the address book in your own cloud"), ("the address of your Nextcloud", "the address of your cloud"), ("deletes it there and in Nextcloud", "deletes it there and in your cloud"),
          ("**iPhone:** If you add your Nextcloud to the iPhone as an account", "**Smartphone:** If you add your cloud to the smartphone as an account"),
          ("as a Word file", "as a text document"), ("as Word", "as a text document"), ("in Obsidian", "in the vault")]


def changelog(lang="de"):
    """Abschnitte „## Neu in X“ aus LIESMICH.md, mit Datum aus der Git-Geschichte von version.txt.
    Versionen vor der Geschichte dieses Repositorys stehen mit Datum in versionsdaten.json."""
    import subprocess
    txt = (REPO / "LIESMICH.md").read_text(encoding="utf-8")
    dates = {}
    try:
        log = subprocess.run(["git", "-C", str(REPO), "log", "--format=%H %cs", "--", "version.txt"],
                             capture_output=True, text=True, timeout=60).stdout.split("\n")
        for line in log:                      # neueste zuerst, also gewinnt am Ende das früheste Datum
            if not line.strip():
                continue
            h, d = line.split()
            v = subprocess.run(["git", "-C", str(REPO), "show", h + ":version.txt"], capture_output=True, text=True).stdout.strip()
            if v:
                dates[v] = d
    except Exception:
        pass
    dates.update(json.loads((HERE / "versionsdaten.json").read_text(encoding="utf-8")))
    out, cur = [], None
    for line in txt.splitlines():
        m = re.match(r"^## Neu in (\S+)(?::\s*(.*))?", line)
        if m and tuple(int(x) for x in re.findall(r"\d+", m.group(1))[:3]) < CHG_FROM:
            break
        if m:
            cur = {"v": m.group(1), "sub": m.group(2) or "", "lines": [], "d": dates.get(m.group(1), "")}
            out.append(cur)
        elif line.startswith("## ") or line.startswith("# "):
            cur = None
        elif cur is not None:
            m = re.match(r"^(\s*[-*] )?(.*?)\s*$", line)
            known = lang == "en" and m.group(2) in EN          # the app shows the same text in its window after an update
            line = (m.group(1) or "") + EN[m.group(2)] if known else line
            for a, b in CHG_EN if known else CHG_NEUTRAL:
                line = line.replace(a, b)
            for w in CHG_WARN.findall(line):
                print("Hinweis Neuigkeiten %s: Produktname „%s“ ergänzen in CHG_NEUTRAL" % (cur["v"], w))
            cur["lines"].append(line)
    return out


def md_inline(t):
    t = E(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


def md_block(lines):
    html, ul = [], False
    for l in lines:
        if re.match(r"^\s*[-*] ", l):
            if not ul:
                html.append("<ul>"); ul = True
            html.append("<li>%s</li>" % md_inline(re.sub(r"^\s*[-*] ", "", l)))
        elif l.strip():
            if ul:
                html.append("</ul>"); ul = False
            html.append("<p>%s</p>" % md_inline(l.strip()))
    if ul:
        html.append("</ul>")
    return "".join(html)


def page_changes(lang):
    T = TXT[lang]
    path, other = PAGES["changes"][0 if lang == "de" else 1], PAGES["changes"][1 if lang == "de" else 0]
    def fd(d):
        if not d:
            return ""
        y, m, dd = d.split("-")
        return "%s.%s.%s" % (dd, m, y) if lang == "de" else "%s-%s-%s" % (y, m, dd)
    items = []
    for c in changelog(lang):
        sub = (" · " + E(c["sub"])) if c["sub"] else ""
        items.append('<article class="chg" id="v%s"><h2><span>%s %s</span>%s<time>%s</time></h2>%s</article>' % (
            E(c["v"]), E(T["ch_ver"]), E(c["v"]), sub, fd(c["d"]), md_block(c["lines"])))
    first, rest = "".join(items[:10]), "".join(items[10:])
    older = '<details class="chgold"><summary>%s (%d)</summary>%s</details>' % (E(T["ch_older"]), len(items) - 10, rest) if rest else ""
    note = '<p class="note blue">%s</p>' % E(T["ch_note"]) if T["ch_note"] else ""
    body = f"""<div class="wrap chgw" style="padding:56px 24px 90px;max-width:860px"><div class="eyebrow">work/place {VERSION}</div>
<h1 style="font-size:clamp(34px,4.4vw,54px)">{E(T['ch_h'])}</h1><p class="lead">{E(T['ch_lead'])}</p>{note}
{first}{older}<p style="margin-top:30px"><a class="btn s" href="{REPO_URL}/blob/main/LIESMICH.md">{gh_icon()}{E(T['ch_all'])}</a></p></div>"""
    return path, layout(lang, path, other, T["ch_title"], body)


def page_install(lang):
    I = installation.T[lang]
    path, other = PAGES["install"][0 if lang == "de" else 1], PAGES["install"][1 if lang == "de" else 0]
    li = lambda rows: "".join(f"<li><b>{E(h)}</b><span>{p}</span></li>" for h, p in rows)
    jump = " ".join(f'<a class="btn s" href="#{a}">{E(x)}</a>' for a, x in I["jump"])
    need = "".join(f"<tr><td><b>{E(h)}</b></td><td>{E(p)}</td></tr>" for h, p in I["need"])
    prob = "".join(f"<details><summary>{E(q)}</summary><p>{E(a)}</p></details>" for q, a in I["prob"])
    dl = f'<p><a class="btn p" href="{DOWNLOAD_URL}">{dl_icon()}{E(I["dl_btn"])}</a></p><p class="mute">{I["dl_note"]}</p>'
    legal = rel(path, PAGES["imprint"][0 if lang == "de" else 1]) + "#rechtliches"
    # Bilder: setup_images.js (Assistent) und die Windows-Prüfung auf GitHub (Installationsfenster)
    pic = lambda name, alt, w, h: '<a class="shot" href="%s"><img src="%s" alt="%s" loading="lazy" decoding="async" width="%d" height="%d"></a>' % ((rel(path, f"bilder/{lang}/{name}.jpg"),) * 2 + (E(alt), w, h))
    window = "".join(f'<figure>{pic("install-" + k, t, 1488, 922)}<figcaption>{E(t)}</figcaption></figure>' for k, t in I["win_shots"])
    setup = "".join(f'<li{"" if k else " class=nopic"}><div><b>{E(h)}</b><span>{p}</span></div>{pic("setup-" + k, h, 1960, 1400) if k else ""}</li>' for k, h, p in I["setup"])
    body = f"""<div class="wrap inst" style="padding:56px 24px 90px;max-width:900px"><div class="eyebrow">{E(I['eyebrow'])}</div>
<h1 style="font-size:clamp(34px,4.4vw,54px)">{E(I['h'])}</h1><p class="lead">{E(I['lead'])}</p>
<p class="cta" style="display:flex;flex-wrap:wrap;gap:10px">{jump}</p>
<h2>{E(I['gh_h'])}</h2><p>{E(I['gh_p'])}</p>
<h2 id="voraussetzungen">{E(I['need_h'])}</h2><table class="tbl"><tbody>{need}</tbody></table>
{dl}
<h2 id="windows">{E(I['win_h'])}</h2><ol class="steps">{li(I['win'])}</ol><p class="note blue">{I['win_done']}</p>
<h3>{E(I['win_shots_h'])}</h3><div class="winshots">{window}</div>
<h2 id="mac">{E(I['mac_h'])}</h2><ol class="steps">{li(I['mac'])}</ol><p class="note blue">{I['mac_done']}</p>
<h2 id="assistent">{E(I['setup_h'])}</h2><p>{E(I['setup_p'])}</p><ol class="steps setup">{setup}</ol>
<h2 id="probleme">{E(I['prob_h'])}</h2>{prob}
<h2 id="aktualisieren">{E(I['upd_h'])}</h2><p>{I['upd_p']}</p>
<p class="note">{E(I['sup'])} <a href="{legal}">{E(I['sup_more'])}</a></p>
</div>"""
    return path, layout(lang, path, other, I["title"], body, cur="install")


def page_info(lang, key):
    """Seiten „Daten und Sicherheit“ und „Mitmachen“ aus seiten.py."""
    I = (seiten.DATEN if key == "data" else seiten.MITMACHEN)[lang]
    path, other = PAGES[key][0 if lang == "de" else 1], PAGES[key][1 if lang == "de" else 0]
    ziel = lambda k: REPO_URL if k == "repo" else REPO_URL + "/issues" if k == "issues" else link(lang, path, k)
    out = []
    for b in I["blocks"]:
        k = b[0]
        if k == "h2":
            out.append(f'<h2 id="{b[2]}">{E(b[1])}</h2>')
        elif k == "p":
            out.append(f"<p>{b[1]}</p>")
        elif k == "note":
            out.append(f'<p class="note blue">{b[1]}</p>')
        elif k == "ul":
            out.append('<ul class="infol">' + "".join(f"<li><b>{E(h)}.</b> {t}</li>" for h, t in b[1]) + "</ul>")
        elif k == "tbl":
            out.append('<table class="tbl"><tbody>' + "".join(f"<tr><td><b>{E(h)}</b></td><td>{t}</td></tr>" for h, t in b[1]) + "</tbody></table>")
        elif k == "cards":
            out.append('<div class="wishg">' + "".join(f'<div class="wish"><span class="wtag">{E(m)}</span><h3>{E(h)}</h3><p>{E(t)}</p></div>' for h, m, t in b[1]) + "</div>")
        elif k == "cta":
            out.append('<p class="cta" style="display:flex;flex-wrap:wrap;gap:10px">' + "".join(
                f'<a class="btn {"p" if i == 0 else "s"}" href="{ziel(z)}">{gh_icon() if z in ("repo", "issues") else ""}{E(t)}</a>' for i, (z, t) in enumerate(b[1])) + "</p>")
    jump = " ".join(f'<a class="btn s" href="#{a}">{E(x)}</a>' for a, x in I["jump"])
    more = " · ".join(f'<a href="{link(lang, path, k)}">{E(t)}</a>' for k, t in I["more"])
    body = f"""<div class="wrap inst info" style="padding:56px 24px 90px;max-width:900px"><div class="eyebrow">{E(I['eyebrow'])}</div>
<h1 style="font-size:clamp(34px,4.4vw,54px)">{E(I['h'])}</h1><p class="lead">{E(I['lead'])}</p>
<p class="cta" style="display:flex;flex-wrap:wrap;gap:10px">{jump}</p>
{"".join(out)}
<p class="mute" style="margin-top:28px">{more}</p>
</div>"""
    return path, layout(lang, path, other, I["title"], body, cur=key, desc=I["lead"][:160])


def page_brain(lang):
    """Seite „Second Brain“: oben das Modell auf einen Blick, darunter dieselben drei Ebenen ausführlich. work/place ist der Rahmen um die beiden anderen."""
    B = second_brain.T[lang]
    path, other = PAGES["brain"][0 if lang == "de" else 1], PAGES["brain"][1 if lang == "de" else 0]
    verweis = lambda t: re.sub(r"(\[\[.*?\]\])", r"<i>\1</i>", t)
    file = lambda d: f'<div class="sbx"><div class="cap">{d["cap"]}</div>' + "".join("<p>" + (f"<b>{verweis(a)}</b>" if a else "") + verweis(b) + "</p>" for a, b in d["ex"]) + "</div>"
    text = lambda d, extra="": f'<h2>{d["h"]}</h2><p class="lead">{d["p"]}</p>' + extra
    tech = lambda d, extra="": '<div class="tech">' + "".join(f"<p>{x}</p>" for x in d["tech"]) + extra + "</div>"
    more = f'<p><a href="{link(lang, path, "data")}">{B["notes"]["more"]}</a></p>'
    box = lambda k, t: f'<div class="{k}"><b>{t[0]}</b><span>{t[1]}</span></div>'
    body = f"""<div class="wrap sb">
<div class="sbtop"><div><div class="eyebrow">{B['title']}</div><h1>{B['h']}</h1><p class="lead">{B['lead']}</p></div>
<div class="model" role="img" aria-label="{E(B['m_label'])}"><div class="mt"><b>work/place</b><span>{B['m_top']}</span></div>{box('ma', B['m_ai'])}<div class="mx"><span>↑ {B['m_up']}</span><span>{B['m_down']} ↓</span></div>{box('mn', B['m_notes'])}</div></div>
<div class="sbf">
<section class="lv">{'<div>' + text(B['top']) + '</div>' + img(lang, path, 'heute', B['top']['alt'], zoom=False) + tech(B['top'])}</section>
<p class="ln">{B['l1']}</p>
<section class="lv la"><div>{text(B['ai'])}</div>{file(B['ai'])}{tech(B['ai'])}</section>
<p class="ln">{B['l2']}</p>
<section class="lv lf"><div>{text(B['notes'])}</div>{file(B['notes'])}{tech(B['notes'], more)}</section>
<section class="lv le"><h2>{B['end_h']}</h2><p class="lead">{B['end']}</p></section>
</div>
<section class="sbv"><div><h2>{B['v_h']}</h2><p>{B['v']}</p></div><div><a class="btn p" href="{second_brain.VIDEO}" rel="noopener">{B['v_b']}</a><a class="btn s" href="{second_brain.CHANNEL}" rel="noopener">{B['v_c']}</a><p class="small mute">{B['v_n']}</p></div></section>
</div>"""
    return path, layout(lang, path, other, B["title"], body, cur="brain", desc=B["lead"][:160])


def dl_icon():
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>'


def gh_icon():
    return ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.4-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.4 1.1 3 .8.1-.6.3-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .8-.3 2.8 1a9.7 9.7 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.9v2.8c0 .3.2.6.7.5A10 10 0 0 0 12 2z"/></svg>')


# ---------------------------------------------------------------- Bauen


HTACCESS = """# work/place-Website (erzeugt von website/bauen.py --live)
# Erst aktivieren, wenn das SSL-Zertifikat für workplace-app.de in konsoleH aktiv ist:
# Dann leitet der Server alles auf https://www.workplace-app.de um.
RewriteEngine On
RewriteCond %{HTTPS} !=on [OR]
RewriteCond %{HTTP_HOST} !^www\\. [NC]
RewriteRule ^ https://www.workplace-app.de%{REQUEST_URI} [L,R=301]

Options -Indexes
DirectoryIndex index.html

AddType text/vtt .vtt
AddType video/mp4 .mp4
AddType font/woff2 .woff2
AddType image/svg+xml .svg
AddDefaultCharset utf-8

<IfModule mod_headers.c>
  Header always set X-Content-Type-Options "nosniff"
  Header always set Referrer-Policy "strict-origin-when-cross-origin"
  Header always set X-Frame-Options "SAMEORIGIN"
  <FilesMatch "\\.(woff2|jpg|png|svg|mp4)$">
    Header set Cache-Control "public, max-age=2592000"
  </FilesMatch>
</IfModule>
"""


FILME = ("werbung-de.mp4", "werbung-de-hochkant.mp4", "funktionen-de.mp4")
_KENN = {}


def mit_kennung(html, seite):
    """Hängt an Bilder, Filme, CSS und JS eine Kennung aus dem Dateiinhalt an (?v=…).

    Browser behalten Bilder und Filme bis zu 30 Tage. Ändert sich eine Datei, ändert sich so auch ihre Adresse,
    und Besucher sehen sofort die neue Version."""
    def neu(m):
        f = (seite.parent / m.group(3)).resolve()
        if not f.is_file():
            return m.group(0)
        if f not in _KENN:
            _KENN[f] = hashlib.sha256(f.read_bytes()).hexdigest()[:8]
        return "%s%s?v=%s%s" % (m.group(1), m.group(3), _KENN[f], m.group(4))
    return re.sub(r'((src|href|data-src|data-src-m|data-vtt|data-chap)=")([^":?#]+\.(?:jpg|png|svg|mp4|vtt|css|js))(")', neu, html)


def dead_links(pages):
    """Interne Links, deren Seite, Datei oder Sprungmarke es im fertigen Ordner nicht gibt."""
    ids = {p: set(re.findall(r'\sid="([^"]+)"', h)) for p, h in pages}
    found = set()
    for p, h in pages:
        for url in re.findall(r'\s(?:href|src|poster)="([^"]*)"', h):
            url = html.unescape(url)            # E-Mail-Links stehen verschleiert in der Seite
            if re.match(r"[a-z]+:|//", url):
                continue
            path, _, mark = url.partition("#")
            path = path.split("?")[0]
            target = posixpath.normpath(posixpath.join(posixpath.dirname(p), path)) if path else p
            if (OUT / target).is_dir():
                target = posixpath.normpath(posixpath.join(target, "index.html"))
            if not (OUT / target).is_file() or (mark and target in ids and mark not in ids[target]):
                found.add("%s: %s" % (p, url))
    return sorted(found)


def main():
    fehlt = [f for f in FILME if not (HERE / "film" / f).is_file()]
    if fehlt and LIVE:
        sys.exit("Abbruch: In website/film/ fehlen %s. Ohne sie zeigt die Startseite „Film folgt“. "
                 "Die Filme aus dem zuletzt ausgelieferten Website-Ordner (assets/film/) dorthin kopieren." % ", ".join(fehlt))
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(HERE / "assets", OUT / "assets")
    shutil.copytree(HERE / "bilder", OUT / "bilder")
    # Gleiches Symbol wie die Handy-App, aber mit dem Namen „Website“, damit beide auf dem Startbildschirm nicht verwechselt werden
    shutil.copy2(REPO / "unterwegs" / "apple-touch-icon.png", OUT / "assets" / "img" / "apple-touch-icon.png")
    if (HERE / "film").is_dir():         # Filme liegen nicht im Repo (zu groß), nur lokal in website/film/
        (OUT / "assets" / "film").mkdir(parents=True, exist_ok=True)
        for f in (HERE / "film").iterdir():
            if f.suffix in (".mp4", ".vtt", ".webm", ".jpg"):
                shutil.copy2(f, OUT / "assets" / "film" / f.name)
    (OUT / "assets" / "img" / "3d").mkdir(parents=True, exist_ok=True)
    for v in set(PK3.values()):
        shutil.copy2(REPO / "web" / "bilder" / (v + ".png"), OUT / "assets" / "img" / "3d" / (v + ".png"))
    shutil.copy2(REPO / "web" / "bilder" / "LIZENZ-Fluent-Emoji.txt", OUT / "assets" / "img" / "3d" / "LIZENZ-Fluent-Emoji.txt")
    css = OUT / "assets" / "site.css"
    css.write_text(css.read_text(encoding="utf-8") + "\n" + pk3_css() + "\n", encoding="utf-8")
    pages = []
    for lang in ("de", "en"):
        pages += [page_home(lang), page_features(lang), page_download(lang), page_legal(lang, "imprint"), page_legal(lang, "privacy"), page_changes(lang), page_install(lang), page_info(lang, "data"), page_info(lang, "contribute"), page_brain(lang)]
        pages += page_manual(lang)
    for p, h in pages:
        f = OUT / p
        f.parent.mkdir(parents=True, exist_ok=True)
        h = neutral(h, "en" if p.startswith("en/") else "de").replace(KEEP, "Claude").replace(KEEP_OBS, "Obsidian")
        h = externe_links(h, "en" if p.startswith("en/") else "de")
        f.write_text(mit_kennung(h, f), encoding="utf-8")
    if LIVE:
        (OUT / "robots.txt").write_text("User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % SITE_URL, encoding="utf-8")
        urls = "".join("<url><loc>%s</loc></url>\n" % E(_abs(p)) for p, _ in pages)
        (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "</urlset>\n", encoding="utf-8")
        (OUT / ".htaccess").write_text(HTACCESS, encoding="utf-8")
    else:
        (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")   # Entwurf: nicht indexieren
    dead = dead_links(pages)
    if dead:
        sys.exit("Abbruch: %d Links führen ins Leere.\n - %s" % (len(dead), "\n - ".join(dead)))
    print("%d Seiten nach %s" % (len(pages), OUT))
    if MISSING:
        print("Ohne englische Übersetzung (%d):" % len(MISSING))
        for m in sorted(MISSING):
            print(" -", m)


if __name__ == "__main__":
    main()
