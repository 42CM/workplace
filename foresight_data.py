"""Foresight: topics, studies and what they say (from 2.39.0: tables topic, source, study, finding, topic_study_off, topic_event and forecast), and the picture of a topic.

Everything the page shows is calculated here from these tables, the vault (foresight.py) and the cached research numbers. None of it is stored, except
a forecast that the user records on purpose: it carries its date, the database refuses every change, and later it shows how often Foresight was right.
Notes never change a topic, a study or a finding.
"""
import datetime as dt
import json
import re
from collections import Counter

import analyse
import cockpit as c
import events_posts
import foresight as F
import project_basics
import quellen
import quellenvorschlag
import task_match

WHAT = {"topic": "Thema", "source": "Quelle", "study": "Studie", "finding": "Aussage", "topic_event": "Ereignis"}
TITLE = {"topic": "name", "source": "name", "study": "title", "finding": "text", "topic_event": "text"}
SAYS = {"topic": "Das Thema", "source": "Die Quelle", "study": "Die Studie", "finding": "Die Aussage", "topic_event": "Das Ereignis"}
PREFIX = {"topic": "top", "source": "src", "study": "stu", "finding": "fin", "topic_event": "tev"}
KINDS = ("", "survey", "statistics", "research", "projection")
USES = ("for_news", "for_events", "for_foresight", "for_clients", "for_overview")
ORIGINS = ("news", "events", "statistics", "research", "association", "consulting", "clients")
NEWS_KINDS = ("", "rss", "web", "podcast", "paywall")
FIELDS = {"topic": ("parent_id", "name", "words", "research_words", "position", "hidden"),
          "source": ("name", "origin", "about", "website", "news_url", "news_kind", "calendar_url", "relation", "sells") + USES,
          "study": ("title", "source_id", "url", "kind", "grade", "published_on", "sample", "off"),
          "finding": ("topic_id", "study_id", "client_group", "text", "series", "unit", "value", "measured", "need", "confirmed_on"),
          "topic_event": ("topic_id", "study_id", "happens_on", "text")}
FLAGS, WHOLE, LINKS = ("hidden", "sells", "off", "need") + USES, ("position", "sample", "measured"), ("parent_id", "topic_id", "source_id", "study_id")
PERCENT = "%"
TAGGED = 5                                       # so many notes with the same tag make it a topic, even if all belong to one project
MOST_TAGGED = 60                                 # more notes with a tag do not lift a proposal any further
WORD = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
FIELD = re.compile(r"([A-ZÄÖÜ][a-zäöüß]{3,}(?:management|strategie|steuerung|entwicklung|förderung|planung|sicherung|beteiligung|modernisierung|transformation|digitalisierung"
                   r"|vorsorge|versorgung|schutz|wirtschaft|bildung|infrastruktur|mobilität|sicherheit|ökosystem))(?:s|es|en|n|e)?")     # German names of a field of work
# tags for the kind of a note or for everyday work, no topic of their own
EVERYDAY = set("""akteure analyse angebot angebote artikel aufgabe aufgaben auswertung bericht besprechung brief buch dashboard design dokument dokumentation email entwurf feedback
foliengliederung folien gespräch gliederung idee ideen info intern kontext konzept konzepte kunde kunden mail meeting modell notiz notizen organisation planung privat präsentation
projekt projekte projektentwicklung projektplanung projektsteuerung protokoll recherche rechnung referenz referenzen ressource ressourcen schulung sitzung standard team termin termine
text thema themen todo weiterentwicklung veranstaltung veranstaltungen vertrag vorlage vorlagen vortrag vorträge website webseite wichtig workshop workshops""".split())
PLACE = re.compile(r"(?:hansestadt|landeshauptstadt|stadt|landkreis|kreis|samtgemeinde|gemeinde|region|land) ([^ ,]{3,})")
LEGAL = re.compile(r",? (?:gmbh|ag|se|kg|ug|ohg|e\.? ?v\.?)(?: .*)?$")


def settings(app):
    """Weights of the measures and the chosen client groups. A value somebody broke in the file counts as not set."""
    try:
        return clean_settings(app.get("foresight") or {})
    except (ValueError, TypeError, AttributeError):
        return clean_settings({})


def folders_off(app):
    """Areas of the vault the user does not want to count. What somebody broke in the file counts as not set."""
    v = app.get("foresight_folders_off")
    return sorted({_line(x, 200) for x in v if _line(x, 200)}) if isinstance(v, list) else []


def clean_settings(v):
    weights = {m: int((v.get("weights") or {}).get(m, F.WEIGHTS[m])) for m in F.MEASURES}
    groups = v.get("groups") or []
    if any(not 0 <= x <= 100 for x in weights.values()) or not isinstance(groups, list):
        raise ValueError("Unbekannte Einstellung für Foresight")
    return {"weights": weights, "groups": list(dict.fromkeys(g for g in (_line(g, 80) for g in groups) if g))}


def _line(s, n=500):
    return re.sub(r"\s+", " ", str("" if s is None else s)).strip()[:n]


def words(s):
    """Search words are separated by a semicolon or a new line."""
    return list(dict.fromkeys(w for w in (_line(x) for x in re.split(r"[;\n]", s or "")) if w))


# ------------------------------------------------------------------ reading
def _rows(k, sql, *args):
    return [dict(r) for r in k.db.execute(sql, args)]


def rows(k, table):
    """Records that count: not deleted, and neither is the topic or study they belong to."""
    if table == "topic":
        return _rows(k, "SELECT t.* FROM topic t LEFT JOIN topic p ON p.id = t.parent_id WHERE t.deleted IS NULL AND p.deleted IS NULL ORDER BY t.position, t.created, t.id")
    if table == "source":
        return _rows(k, "SELECT * FROM source WHERE deleted IS NULL ORDER BY name COLLATE NOCASE, id")
    if table == "study":
        return _rows(k, "SELECT * FROM study WHERE deleted IS NULL ORDER BY title, id")
    if table == "topic_event":
        return _rows(k, "SELECT e.* FROM topic_event e JOIN topic t ON t.id = e.topic_id LEFT JOIN topic p ON p.id = t.parent_id WHERE e.deleted IS NULL AND t.deleted IS NULL AND p.deleted IS NULL "
                        "ORDER BY e.happens_on, e.created, e.id")
    return _rows(k, "SELECT f.* FROM finding f JOIN topic t ON t.id = f.topic_id LEFT JOIN topic p ON p.id = t.parent_id JOIN study s ON s.id = f.study_id "
                    "WHERE f.deleted IS NULL AND t.deleted IS NULL AND p.deleted IS NULL AND s.deleted IS NULL ORDER BY f.measured, f.created, f.id")


# ------------------------------------------------------------------ writing
def _value(k, field, x):
    """One value as the database takes it. Empty stays empty and never becomes a 0."""
    empty = x is None or str(x).strip() == ""
    if field in FLAGS:
        return int(bool(x))
    if field in LINKS:
        return None if empty else str(x)
    if field in ("words", "research_words"):
        return "; ".join(words(x))
    if field in WHOLE or field == "value":
        if empty:
            return 0 if field == "position" else None
        try:
            n = float(str(x).strip().replace(",", ".")) if field == "value" else int(str(x).strip())
        except ValueError:
            raise k.Error("Bitte eine Zahl eintragen: %s" % _line(x, 40))
        if n != n or abs(n) > 1e12:
            raise k.Error("Diese Zahl ist zu groß.")
        return n
    if field in ("published_on", "confirmed_on"):
        s = _line(x)
        return s or None
    return _line(x, 2000 if field == "text" else 500)


def _date(s, short):
    """YYYY-MM-DD, with short also YYYY and YYYY-MM."""
    m = re.fullmatch(r"(\d{4})(?:-(\d\d))?(?:-(\d\d))?", s)
    if not m or not short and not m[3]:
        return False
    try:
        dt.date(int(m[1]), int(m[2] or 1), int(m[3] or 1))
    except ValueError:
        return False
    return True


def _check(k, table, v, rid):
    if len(v.get(TITLE[table]) or "") < 2:
        raise k.Error({"topic": "Bitte einen Namen eintragen.", "source": "Bitte einen Namen eintragen.", "study": "Bitte einen Titel eintragen.", "finding": "Bitte eintragen, was die Studie sagt.",
                       "topic_event": "Bitte eintragen, was passiert."}[table])
    if table == "topic":
        up = v.get("parent_id")
        L = rows(k, "topic")
        if up and (up == rid or not any(t["id"] == up and not t["parent_id"] for t in L) or any(t["parent_id"] == rid for t in L if rid)):
            raise k.Error("Ein Unterthema gehört zu einem Thema und hat selbst keine Unterthemen.")
        if any(t["name"].casefold() == v["name"].casefold() and t["parent_id"] == up and t["id"] != rid for t in L):
            raise k.Error("„%s“ gibt es schon." % v["name"])
    elif table == "source":
        if any(v.get(f) and not re.match(r"https?://[^\s/]+", v[f], re.I) for f in ("website", "news_url", "calendar_url")):
            raise k.Error("Die Adresse beginnt mit http:// oder https://.")
        if v.get("origin", "news") not in ORIGINS or v.get("news_kind", "") not in NEWS_KINDS:
            raise k.Error("Unbekannte Herkunft oder Art")
        bare = lambda url: url.rstrip("/").casefold()
        for s in rows(k, "source"):
            if s["id"] != rid and (s["name"].casefold() == v["name"].casefold() or any(v.get(f) and bare(s[f]) == bare(v[f]) for f in ("news_url", "calendar_url"))):
                raise k.Error("Diese Quelle gibt es schon: „%s“." % s["name"])
    elif table == "study":
        if v.get("source_id") and not any(s["id"] == v["source_id"] for s in rows(k, "source")):
            raise k.Error("Die Quelle dazu gibt es nicht. Bitte neu laden.")
        if v.get("url") and not re.match(r"https?://[^\s/]+", v["url"], re.I):
            raise k.Error("Die Adresse beginnt mit http:// oder https://.")
        if v.get("published_on") and not _date(v["published_on"], True):
            raise k.Error("Erschienen am: bitte als JJJJ, JJJJ-MM oder JJJJ-MM-TT.")
        if v.get("kind", "") not in KINDS or v.get("grade", "") not in ("", "A", "B", "C", "D"):
            raise k.Error("Unbekannte Art oder Belegstufe")
        if v.get("sample") is not None and v["sample"] < 1:
            raise k.Error("Die Stichprobe ist eine Zahl ab 1.")
        same = next((s for s in rows(k, "study") if v.get("url") and s["url"].rstrip("/") == v["url"].rstrip("/") and s["id"] != rid), None)
        if same:
            raise k.Error("Diese Studie gibt es schon: „%s“." % same["title"])
    elif table == "topic_event":
        if not any(t["id"] == v.get("topic_id") for t in rows(k, "topic")) or v.get("study_id") and not any(s["id"] == v["study_id"] for s in rows(k, "study")):
            raise k.Error("Thema oder Studie gibt es nicht mehr. Bitte neu laden.")
        if not _date(v.get("happens_on") or "", True):
            raise k.Error("Zeitpunkt: bitte als JJJJ, JJJJ-MM oder JJJJ-MM-TT.")
    else:
        for f, t in (("topic_id", "topic"), ("study_id", "study")):
            if not any(r["id"] == v.get(f) for r in rows(k, t)):
                raise k.Error("%s dazu gibt es nicht. Bitte neu laden." % SAYS[t])
        if (v.get("value") is None) != (v.get("measured") is None):
            raise k.Error("Ein Wert braucht das Jahr der Messung und umgekehrt.")
        if v.get("measured") is not None and not 1900 <= v["measured"] <= 2100:
            raise k.Error("Das Jahr der Messung stimmt nicht.")
        if v.get("unit") == PERCENT and v.get("value") is not None and not 0 <= v["value"] <= 100:
            raise k.Error("Ein Anteil liegt zwischen 0 und 100 Prozent.")
        if v.get("confirmed_on") and not _date(v["confirmed_on"], False):
            raise k.Error("Bestätigt am: bitte als JJJJ-MM-TT.")


def save(k, table, data, rid=None):
    """A new record or changed fields of one. Returns its id."""
    if table not in FIELDS:
        raise k.Error("Unbekannte Art")
    with k.lock, k._tx():
        old = events_posts.get(k, table, rid) if rid else None
        if rid and (not old or old["deleted"]):
            raise k.Error("%s gibt es nicht mehr. Bitte neu laden." % SAYS[table])
        v = {f: _value(k, f, data[f]) for f in FIELDS[table] if f in data}
        if table == "topic" and not old and "position" not in v:
            v["position"] = k.db.execute("SELECT coalesce(max(position), 0) + 1 FROM topic WHERE deleted IS NULL").fetchone()[0]
        full = dict(old or {}, **v)
        if old and "confirmed_on" in old and "confirmed_on" not in v and any(old[f] != v[f] for f in ("text", "value", "measured", "unit", "client_group", "series", "study_id", "need") if f in v and f in old):
            v["confirmed_on"] = full["confirmed_on"] = None          # confirmed was the former content
        _check(k, table, full, rid)
        if old and all(old[f] == x for f, x in v.items()):
            return rid
        now, new = dt.datetime.now().isoformat(timespec="seconds"), rid or project_basics.new_id(PREFIX[table])
        events_posts._write(k, table, new, dict(v, changed=now, **({} if old else {"created": now})))
        k._log(table, new, "geändert" if old else "angelegt", "%s %s: %s" % (WHAT[table], "geändert" if old else "eingetragen", full[TITLE[table]][:200]), old, events_posts.get(k, table, new))
    return new


def source_for(k, name, sells=False, origin="research"):
    """Id of the source with this name, upper and lower case aside. A new one counts for Foresight and for client studies. No name, no source."""
    name = _line(name)
    if not name:
        return None
    with k.lock, k._tx():
        have = next((s["id"] for s in rows(k, "source") if s["name"].casefold() == name.casefold()), None)
        return have or save(k, "source", {"name": name, "origin": origin, "sells": sells, "for_foresight": True, "for_clients": True})


def delete(k, table, rid):
    """Marks the record as deleted. What belongs to it stays and comes back with it."""
    if table not in FIELDS:
        raise k.Error("Unbekannte Art")
    with k.lock, k._tx():
        old = events_posts.get(k, table, rid)
        if not old or old["deleted"]:
            raise k.Error("%s gibt es nicht mehr. Bitte neu laden." % SAYS[table])
        if table == "source" and any(s["source_id"] == rid for s in rows(k, "study")):
            raise k.Error("Zu dieser Quelle gibt es Studien. Schalte sie aus, statt sie zu löschen.")
        events_posts._write(k, table, rid, {"deleted": dt.datetime.now().isoformat(timespec="seconds")})
        k._log(table, rid, "gelöscht", "%s gelöscht: %s" % (WHAT[table], old[TITLE[table]][:200]), old, events_posts.get(k, table, rid))


def switch(k, topic, study, off):
    """A study does not count for one topic and its subtopics, or counts again."""
    with k.lock, k._tx():
        if not any(t["id"] == topic for t in rows(k, "topic")) or not any(s["id"] == study for s in rows(k, "study")):
            raise k.Error("Thema oder Studie gibt es nicht mehr. Bitte neu laden.")
        if off:
            k.db.execute("INSERT OR IGNORE INTO topic_study_off (topic_id, study_id) VALUES (?, ?)", (topic, study))
        else:
            k.db.execute("DELETE FROM topic_study_off WHERE topic_id = ? AND study_id = ?", (topic, study))


def merge(k, topic, into):
    """Puts a topic and its subtopics under another topic, which then also finds its projects. Nothing is deleted. Returns the log entries, for the way back."""
    out = []

    def put(rid, data):
        before = k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]
        save(k, "topic", data, rid)
        after = k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]
        if after != before:
            out.append(after)
    with k.lock, k._tx():
        L = {t["id"]: t for t in rows(k, "topic")}
        if topic == into or not all(t in L and not L[t]["parent_id"] for t in (topic, into)):
            raise k.Error("Eines der beiden Themen gibt es nicht mehr. Bitte neu laden.")
        own = lambda t, f: words(L[t][f]) or ([L[t]["name"]] if f == "words" else [])
        for s in [t for t in L.values() if t["parent_id"] == topic]:
            put(s["id"], {"parent_id": into})
            k.db.execute("INSERT OR IGNORE INTO topic_study_off (topic_id, study_id) SELECT ?, study_id FROM topic_study_off WHERE topic_id = ?", (s["id"], topic))
        put(topic, {"parent_id": into})
        put(into, {f: "; ".join(own(into, f) + own(topic, f)) for f in ("words", "research_words")})
    return out


def extend(k, items):
    """Creates topics and adds words and subtopics to existing ones, all or nothing. items: [{"id" or "name" (and "parent_id"), "words", "research_words", "subs": [{"name", …}]}].
    Returns the ids of the topics and the log entries, for the way back."""
    last = lambda: k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]
    ids, out = [], []

    def put(data, rid=None):
        before = last()
        rid = save(k, "topic", data, rid)
        if last() != before:
            out.append(last())
        return rid
    joined = lambda x, f, old=(): "; ".join([*old, *(w for w in x.get(f) or () if isinstance(w, str))])
    with k.lock, k._tx():
        for x in items:
            t = next((t for t in rows(k, "topic") if t["id"] == x.get("id")), None)
            if x.get("id") and not t:
                raise k.Error("Das Thema gibt es nicht mehr. Bitte neu laden.")
            if t:                                        # without words the name counts. With the first one it has to stand among them
                old = {"words": words(t["words"]) or ([t["name"]] if x.get("words") else []), "research_words": words(t["research_words"])}
                rid = put({f: joined(x, f, old[f]) for f in old}, t["id"])
            else:
                rid = put({"name": x.get("name"), "parent_id": x.get("parent_id"), "words": joined(x, "words"), "research_words": joined(x, "research_words")})
            for s in x.get("subs") or ():
                have = next((h for h in rows(k, "topic") if h["id"] == s.get("id") and h["parent_id"] == rid), None)
                if s.get("id") and not have:
                    raise k.Error("Das Unterthema gibt es nicht mehr. Bitte neu laden.")
                if have:                                 # a subtopic that had no words yet
                    old = {"words": words(have["words"]) or ([have["name"]] if s.get("words") else []), "research_words": words(have["research_words"])}
                    put({f: joined(s, f, old[f]) for f in old}, have["id"])
                    continue
                put({"name": s.get("name"), "parent_id": rid, "words": joined(s, "words", [s.get("name") or ""]) if s.get("words") else "", "research_words": joined(s, "research_words")})
            ids.append(rid)
    return ids, out


def take_back(k, numbers):
    """Takes back entries of the log about topics, the last one first."""
    with k.lock, k._tx():
        for nr in sorted({int(n) for n in numbers}, reverse=True):
            r = k.db.execute("SELECT typ FROM protokoll WHERE nr = ?", (nr,)).fetchone()
            if not r or r["typ"] != "topic":
                raise k.Error("Das lässt sich nicht mehr zurücknehmen.")
            k.undo(nr)


def unmerge(k, topic, numbers):
    """Takes back what merge did, the last step first."""
    with k.lock, k._tx():
        take_back(k, numbers)
        k.db.execute("DELETE FROM topic_study_off WHERE topic_id IN (SELECT id FROM topic WHERE parent_id = ?) AND study_id IN (SELECT study_id FROM topic_study_off WHERE topic_id = ?)", (topic, topic))


# ------------------------------------------------------------------ what counts for a topic
def _used(source, finding):
    return not source or bool(source["for_clients" if finding["client_group"] else "for_foresight"])


def projected(study, finding, today=None):
    """A forecast of somebody else and no measurement: the year lies after the publication of a study of that kind, or after today."""
    last = int(study["published_on"][:4]) if study["kind"] == "projection" and study["published_on"] else (today or dt.date.today()).year
    return finding["measured"] is not None and finding["measured"] > last


def counting(k):
    """{topic id: findings that count}: confirmed by the user, of a study that is switched on and a source that is used for it:
    for_clients for what it says about a client group, for_foresight for everything else. A study without a source counts. A topic also holds those of its subtopics."""
    topics = {t["id"]: t for t in rows(k, "topic")}
    off = {(r["topic_id"], r["study_id"]) for r in _rows(k, "SELECT * FROM topic_study_off")}
    used = {s["id"]: s for s in rows(k, "source")}
    every = {s["id"]: s for s in rows(k, "study")}
    studies = {i: used.get(s["source_id"]) for i, s in every.items() if not s["off"]}
    out = {t: [] for t in topics}
    for f in rows(k, "finding"):
        up = topics[f["topic_id"]]["parent_id"]
        if f["confirmed_on"] and f["study_id"] in studies and _used(studies[f["study_id"]], f) and not {(f["topic_id"], f["study_id"]), (up, f["study_id"])} & off:
            f = dict(f, projected=projected(every[f["study_id"]], f))
            for t in {f["topic_id"], up} - {None}:
                out[t].append(f)
    return out


def _series(findings, group=""):
    """{series: {study: [(year, percent)]}} of one client group, "" is the market. Only what was measured."""
    out = {}
    for f in findings:
        if f["series"] and f["unit"] == PERCENT and f["value"] is not None and f["client_group"] == group and not f["projected"]:
            out.setdefault(f["series"], {}).setdefault(f["study_id"], {})[f["measured"]] = f["value"]
    return {s: {i: sorted(p.items()) for i, p in sorted(S.items())} for s, S in sorted(out.items())}


def record(k, topic, until, today=None):
    """Records what the calculation says today about the market of a topic, one row per series and year. A second click on the same day adds nothing."""
    today, n = today or dt.date.today(), 0
    with k.lock, k._tx():
        found = counting(k)
        if topic not in found:
            raise k.Error("Das Thema gibt es nicht mehr. Bitte neu laden.")
        for series, S in _series(found[topic]).items():
            m = F.market(S, until)
            for year, span in F.outlook(S[m["lead"]], until).items():
                if year > today.year:
                    n += k.db.execute("INSERT OR IGNORE INTO forecast (id, topic_id, study_id, series, year, low, middle, high, fixed_on) VALUES (?,?,?,?,?,?,?,?,?)",
                                      (project_basics.new_id("for"), topic, m["lead"], series, year, span[0], span[2], span[4], today.isoformat())).rowcount
    return n


def checked(k, today=None):
    """The recorded forecasts, each with the value that was measured later by the same study, and whether it lies inside the span."""
    studies = {s["id"]: s for s in rows(k, "study")}
    real = {(f["study_id"], f["series"], f["measured"], f["topic_id"]): f["value"] for f in rows(k, "finding")
            if f["confirmed_on"] and not f["client_group"] and f["unit"] == PERCENT and f["study_id"] in studies and not projected(studies[f["study_id"]], f, today)}
    top = {t["id"]: t["parent_id"] or t["id"] for t in rows(k, "topic")}            # a topic may have been put under another one since
    out = []
    for r in _rows(k, "SELECT * FROM forecast ORDER BY fixed_on, year, id"):
        v = next((real[key] for t in [r["topic_id"]] + [i for i, up in top.items() if up == top.get(r["topic_id"])] if (key := (r["study_id"], r["series"], r["year"], t)) in real), None)
        out.append(dict(r, measured=v, hit=None if v is None else r["low"] <= v <= r["high"]))
    return out


# ------------------------------------------------------------------ the picture
def demand(k):
    """Offers sent and orders placed as pairs (path of the project note, date)."""
    return [(r["path"], r["day"][:10]) for r in k.db.execute(
        "SELECT d.path, x.day FROM (SELECT projekt_id, issued_on AS day FROM document_version WHERE kind = 'offer' AND status <> 'draft' AND deleted IS NULL "
        "UNION SELECT projekt_id, ordered_on FROM contract WHERE deleted IS NULL) x JOIN projekt p ON p.id = x.projekt_id JOIN document d ON d.id = p.document_id "
        "WHERE p.geloescht IS NULL AND x.day IS NOT NULL")]


def query(s):
    """Search words as one question to OpenAlex: any of them, each as a fixed phrase."""
    return " OR ".join('"%s"' % w.replace('"', "") for w in words(s))


_last = {"key": None, "counted": None}            # the last count, kept in memory only


def _count(vault, asked, topics, today, off=()):
    """Counts the vault again only after a note, a topic, an offer or the day changed."""
    key = json.dumps([str(vault), sorted((rel, mt) for p, rel, mt in analyse._scan(vault)), asked, topics, today.isoformat(), list(off)])
    if _last["key"] != key:
        _last.update(counted=F.count(*F.read_work(vault, asked, off), topics, today), key=key)
    return _last["counted"]


def _named(name):
    """Two spellings of one name: small letters, hyphens and underlines as spaces."""
    return " ".join(re.sub(r"[-_/]", " ", name.casefold()).split())


def pair(a, b):
    """Name of the proposal to put topic a under b, for a „Nein“ that stays."""
    return "%s › %s" % (a, b)


def _places(k, vault, folders):
    """Words that name a region, a town or a company, so a tag with them is not a topic. From the regions under „Quellen“, the organisations and the folders of clients."""
    out = {_named(x) for r in quellen.terms(vault)["region"] for x in [r["name"]] + r["terms"]}
    for name in [_named(r["name"]) for r in _rows(k, "SELECT name FROM organisation WHERE geloescht IS NULL")] + list(folders):
        short = LEGAL.sub("", name)
        if (m := PLACE.match(name)):
            out.add(m.group(1))
        if short != name and " " not in short:
            out.add(short)
        if "&" in short:                         # „Muster & Bits GmbH“ is written muster-and-bits as a tag
            out |= {short.replace("&", x) for x in ("and", "und")}
    return out - {""}


def _spelled(name):
    """Key of a tag: „foerdermittel“ and „fördermittel“ are one word."""
    return re.sub("ae|oe|ue", lambda m: {"ae": "ä", "oe": "ö", "ue": "ü"}[m.group()], _named(name))


def proposals(k, vault, today=None, most=24, off=()):
    """Topics the user could create: what stands as a topic under „Quellen“, tags used in several projects or in many notes, daily notes included, and fields of
    work in the text („Fördermittelmanagement“) even if nobody set them as a tag. Names of clients, persons and places, everyday words, existing topics and refused ones
    stay out. So does a tag named like a project, unless other projects use it too. Only a proposal, nothing is created."""
    units, days = F.read_work(vault, off=off)
    have = {_named(x) for t in rows(k, "topic") for x in [t["name"]] + words(t["words"])}
    have |= {_named(r["name"]) for r in _rows(k, "SELECT name FROM organisation WHERE geloescht IS NULL UNION SELECT name FROM person WHERE geloescht IS NULL")}
    folders = {}                                 # names of clients and projects: {name: projects in such a folder}
    for u in units:
        for part in u["id"].split("/")[1:] if u["id"].startswith(c.PATHS["projects"] + "/") else ():
            folders.setdefault(_named(part), set()).add(u["id"])
    have |= {_named(x) for x in task_match.refused_topics(k)}
    places, found = _places(k, vault, folders), {}
    for t in quellen.terms(vault)["themen"]:
        if t.get("terms") and not quellenvorschlag.PLATZHALTER.match(t["name"]):
            found.setdefault(_spelled(t["name"]), {"name": t["name"], "words": list(t["terms"]), "from": "sources"})
    written = [Counter(WORD.findall(u["text"])) for u in units]                  # the words of every project as they are written
    total = Counter()
    for W in written:
        total.update(W)
    inside, usual = [], {w.casefold() for w in total}
    for W in written:
        small = Counter()
        for w, x in W.items():
            small[w.casefold()] += x
        inside.append(small)
    tags = {}
    for t, x in F.labels(vault, off).items():
        if len(t) > 2 and t.lower() not in c.CONTROL_TAGS and not t.lower().startswith("status/"):
            y = tags.setdefault(_spelled(t), {"notes": 0, "units": set(), "written": set()})
            y["notes"], y["units"], y["written"] = y["notes"] + x["notes"], y["units"] | x["units"], y["written"] | {t}
            if _spelled(t) in usual:             # the tag says „foerdermittel“, the text „Fördermittel“
                y["written"].add(_spelled(t))
    places = {_spelled(x) for x in places}
    folders = {_spelled(x): ids for x, ids in folders.items()}
    free = lambda key, ids: key not in EVERYDAY and not any(" %s " % x in " %s " % key for x in places) and not (key in folders and len(ids - folders[key]) < 3)
    for key, x in tags.items():
        if (len(x["units"]) >= 3 or x["notes"] >= TAGGED) and free(key, x["units"]):
            best = sorted(x["written"], key=lambda t: (_named(t) != key, t))
            name = re.sub(r"[-_/]", " ", best[0])
            shown = name.upper() if len(name) <= 5 and total[name.upper()] > total[name.capitalize()] else name[:1].upper() + name[1:]
            found.setdefault(key, {"name": shown, "words": list(dict.fromkeys([name] + best)), "from": "tags"})
    stands, field = {}, {w: m.group(1) for w in total if (m := FIELD.fullmatch(w))}
    for W, u in zip(written, units):
        for w in field.keys() & W.keys():
            stands.setdefault(_spelled(field[w]), (field[w], Counter()))[1][u["id"]] += W[w]
    for key, (w, ids) in stands.items():
        if sum(1 for x in ids.values() if x >= F.MENTIONS) >= 3 and free(key, set(ids)):
            found.setdefault(key, {"name": w, "words": [w], "from": "text"})

    def rank(x, projects):
        """A field of work says more than a single word, and it means the same wherever it stands: a project with one mention counts half. An abbreviation is
        often the name of a project. One large project with its tag in every note must not push the others away."""
        if FIELD.fullmatch(x["name"]):
            projects = 1.5 * (projects + max(0, len(stands.get(x["id"], ("", ()))[1]) - projects) / 2)
        return (projects + min(x["tagged"], MOST_TAGGED) / 3) * (.5 if x["name"].upper() == x["name"] else 1)
    had = {_spelled(x) for x in have}
    L = [dict(x, id=key, tagged=tags.get(_spelled(key), {}).get("notes", 0)) for key, x in found.items() if _spelled(key) not in had]
    first = {x["id"]: max(sum(1 for n in inside if n[w.casefold()] >= F.MENTIONS) for w in x["words"] + [x["name"]]) for x in L}
    L = sorted(L, key=lambda x: (x["from"] != "sources", -rank(x, max(first[x["id"]], len(tags.get(x["id"], {}).get("units", ())))), x["name"]))[:2 * most]      # counting exactly takes long
    n = F.count(units, days, L, today or dt.date.today())["topics"]
    L = [dict(x, projects=n[x["id"]]["all"], days=n[x["id"]]["days"]) for x in L]
    return sorted((x for x in L if x["projects"] or x["days"]), key=lambda x: (-rank(x, x["projects"]), -x["days"], x["name"]))[:most]


def view(k, vault, app, until, today=None, load=False, fetch=F._fetch):
    """Everything the page shows. load: ask OpenAlex for research numbers that are missing or old, otherwise only the cached ones."""
    today, cfg, topics, found, off = today or dt.date.today(), settings(app), rows(k, "topic"), counting(k), folders_off(app)
    tops = [t for t in topics if not t["parent_id"]]
    subs = {t["id"]: [s for s in topics if s["parent_id"] == t["id"]] for t in tops}
    counted = _count(vault, demand(k), [{"id": t["id"], "words": words(t["words"]) or [t["name"]],
                      "subs": [{"id": s["id"], "words": words(s["words"]) or [s["name"]]} for s in subs[t["id"]]]} for t in tops], today, off)
    points = F.measures(counted)
    res = F.research([query(t["research_words"]) for t in topics if not t["hidden"]], fetch=fetch, load=load)
    total = res["years"].get("", {})

    def research(t):
        years = res["years"].get(query(t["research_words"])) if t["research_words"] else None
        return {"share": F.share(years, total, today), "growth": F.growth(years, total, today)} if years is not None and total else None

    def clients(t):
        return [f for f in found[t["id"]] if f["client_group"] and (not cfg["groups"] or f["client_group"] in cfg["groups"])]

    def market(t):
        return {s: dict(F.market(S, until), points=S, single={i: F.outlook(p, until) for i, p in S.items()},
                        check=F.backtest(max(S.values(), key=len))) for s, S in _series(found[t["id"]]).items()}

    def groups(t, lead):
        """Measured values of the chosen client groups. They get an outlook only if the market answers the same question."""
        return [{"group": g, "series": s, "study": i, "points": p, "years": F.clients_outlook(p[-1], lead[s]["points"][lead[s]["lead"]], until) if s in lead else {}}
                for g in sorted({f["client_group"] for f in clients(t)}) for s, S in _series(found[t["id"]], g).items() for i, p in S.items()]
    out = []
    for t in tops:
        n, about, r = counted["topics"][t["id"]], clients(t), research(t)
        value, span, M = F.score(points[t["id"]], cfg["weights"]), F.score_range(points[t["id"]], cfg["weights"]), market(t)

        def advice(v):
            return F.advice(v, n["active"], bool(about), any(f["need"] for f in about), n["demand"][-1] > 0)
        out.append(dict(t, counted={x: y for x, y in n.items() if x != "subs"}, measures=points[t["id"]], value=value, range=span, research=r,
                        advice=advice(value[-1]) if value else None, steady=bool(span) and advice(span[0]) == advice(span[1]),
                        market=M, clients=groups(t, M),
                        subs=[dict(s, counted=n["subs"][s["id"]], research=(x := research(s)),
                                   relevance=F.relevance(n["subs"][s["id"]]["projects"], counted["all"], bool(clients(s)), x and x["growth"])) for s in subs[t["id"]]]))
    every, names = {s["id"]: s for s in rows(k, "study")}, {t["id"]: t["name"] for t in tops}
    no = {_named(x) for x in task_match.refused_topics(k)}
    near = [dict(topic=a, into=b, shared=n, of=m) for a, b, n, m in counted["near"] if _named(pair(names[a], names[b])) not in no]
    return {"since": counted["since"], "projects": counted["all"], "topics": out, "sources": rows(k, "source"), "studies": rows(k, "study"), "findings": [dict(f, projected=projected(every[f["study_id"]], f, today)) for f in rows(k, "finding") if f["study_id"] in every],
            "off": _rows(k, "SELECT * FROM topic_study_off ORDER BY topic_id, study_id"), "forecasts": checked(k, today), "settings": cfg, "today": today.isoformat(), "until": until,
            "needed": F.threshold(counted["all"]),
            "events": rows(k, "topic_event"), "folders": F.folders(vault, off),
            "groups": sorted({f["client_group"] for f in rows(k, "finding")} - {""}), "near": near, "missing": len(res["missing"]), "error": res["error"]}
