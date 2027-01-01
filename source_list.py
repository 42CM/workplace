"""Sources for News, events, Foresight, client studies and the overview (table source), one place for all of them.

Until now the news sources stood in Quellen.md and the event calendars in Veranstaltungen.md below "Feeds". take_over() reads both once.
After that the two notes are written from the database (note_news, note_events) and never read for sources again. Topics, region and search
words stay in Quellen.md.
"""
import datetime as dt
import re
import urllib.parse

import foresight_data

DONE = "sources_taken_over"             # meta: the report
OFF = ("aus", "pausiert")
KINDS = {"rss": "rss", "web": "web", "podcast": "podcast", "paywall": "paywall"}
HEAD = ["Quelle", "Art", "Adresse", "Bezug", "Genutzt für"]
USE_NAMES = (("for_news", "News"), ("for_events", "Events"), ("for_foresight", "Foresight"), ("for_clients", "Kunden"), ("for_overview", "Überblick"))
NOTE = "> Diese Tabelle schreibt work/place aus der Datenbank, bei jeder Änderung neu. Quellen änderst du in work/place unter Einstellungen › Quellen und KI."
FEED_NOTE = "> Diese Liste schreibt work/place aus der Datenbank, bei jeder Änderung neu. Quellen änderst du in work/place unter Einstellungen › Quellen und KI."
FORMER = ("Quellen zu einzelnen Organisationen, zum Beispiel eine Google-News-Suche nach ihrem Namen.", "- **Art:** `rss` (Feed", "- **Status:** pflegst du selbst", "- **Bezug:** Thema oder Kürzel")     # lines of the former template
INTRO = ("Am einfachsten pflegst du sie in work/place unter Einstellungen › Quellen: News & Events. Du kannst sie auch direkt hier ändern.",
         "Die Quellen pflegst du in work/place unter Einstellungen › Quellen und KI, die Suchbegriffe dort oder direkt hier.")
BY_KIND = {"Verband": "association", "Institut": "research"}        # kinds of the catalogue web/fields.json


def _plain(s):
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", str(s or "").replace("\\|", "|"))
    return re.sub(r"\s+", " ", re.sub(r"[*`]+", "", s)).strip()


def host(url):
    try:
        return re.sub(r"^www\.", "", (urllib.parse.urlparse(url).hostname or "").lower())
    except ValueError:
        return ""


def same_url(a, b):
    """The form in which the database compares two addresses."""
    return a.rstrip("/").casefold() == b.rstrip("/").casefold()


# ---------------------------------------------------------------- what the pages use
def news(k):
    """Sources that are read for News or for the overview."""
    return [{"name": s["name"], "art": s["news_kind"] or "web", "url": s["news_url"], "bezug": s["relation"], "section": s["about"], "status": "",
             "page": bool(s["for_news"]), "overview": bool(s["for_overview"])} for s in foresight_data.rows(k, "source") if s["news_url"] and (s["for_news"] or s["for_overview"])]


def muted(k):
    """Addresses that are switched off for News and for the overview: what was read earlier is not shown either."""
    return [s["news_url"] for s in foresight_data.rows(k, "source") if s["news_url"] and not (s["for_news"] or s["for_overview"])]


def calendars(k):
    return [s["calendar_url"] for s in foresight_data.rows(k, "source") if s["calendar_url"] and s["for_events"]]


def listing(k):
    """All sources for the settings. studies: how many the user has, waiting: a source that only has findings nobody confirmed yet."""
    findings, studies = {}, {}
    for f in foresight_data.rows(k, "finding"):
        findings.setdefault(f["study_id"], []).append(bool(f["confirmed_on"]))
    for s in foresight_data.rows(k, "study"):
        studies.setdefault(s["source_id"], []).append(s["id"])
    out = []
    for s in foresight_data.rows(k, "source"):
        L = studies.get(s["id"], [])
        kept = [i for i in L if i not in findings or any(findings[i])]
        out.append(dict({f: s[f] for f in ("id",) + foresight_data.FIELDS["source"]}, studies=len(kept), waiting=bool(L) and not kept and not s["news_url"] and not s["calendar_url"]))
    return out


# ---------------------------------------------------------------- writing
def put(k, data, uses=()):
    """Enters a source or adds to the one with the same name or address. What is there already is kept, only empty fields are filled. Returns (id, new)."""
    with k.lock, k._tx():
        L = foresight_data.rows(k, "source")
        have = next((s for s in L if any(data.get(f) and s[f] and same_url(s[f], data[f]) for f in ("news_url", "calendar_url"))), None) \
            or next((s for s in L if s["name"].casefold() == _plain(data.get("name")).casefold()), None)
        on = {u: True for u in uses if u in foresight_data.USES}
        if not have:
            return foresight_data.save(k, "source", dict(data, **on)), True
        if all(not data.get(f) or have[f] and same_url(have[f], data[f]) for f in ("news_url", "calendar_url")) and all(have[u] for u in on):
            return have["id"], False
        if any(data.get(f) and have[f] and not same_url(have[f], data[f]) for f in ("news_url", "calendar_url")):       # a second feed of the same house
            return foresight_data.save(k, "source", dict(data, name=free_name(L, data["name"], data.get("news_url") or data.get("calendar_url") or ""), **on)), True
        more = {f: data[f] for f in ("website", "news_url", "news_kind", "calendar_url", "about", "relation") if data.get(f) and not have[f]}
        return foresight_data.save(k, "source", dict(more, **on), have["id"]), True


def free_name(rows, name, url=""):
    """A name no other source has: with the address, then with a number."""
    taken, name = {s["name"].casefold() for s in rows}, _plain(name)
    for x in [name] + (["%s (%s)" % (name, host(url))] if host(url) else []):
        if x.casefold() not in taken:
            return x
    n = 2
    while ("%s %d" % (name, n)).casefold() in taken:
        n += 1
    return "%s %d" % (name, n)


# ---------------------------------------------------------------- once: out of the two notes
def read_news(text):
    """Rows of every table with the column "Adresse", each with the heading above it."""
    out, section, header = [], "", None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if s.startswith("## "):
            section, header = s[3:].strip(), None
        elif not s.startswith("|"):
            header = None
        elif not re.match(r"^\|\s*:?-", s):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", s.strip("|"))]
            if header is None:
                header = [c.lower() for c in cells]
                continue
            g = lambda key: next((cells[i] for i, h in enumerate(header) if h.startswith(key) and i < len(cells)), "")
            if g("quelle") and any(h.startswith("adresse") for h in header):
                url = re.search(r"https?://[^\s|>\]]+", g("adresse"))
                out.append({"name": _plain(g("quelle")), "url": url.group(0) if url else "", "art": KINDS.get(g("art").lower().strip("` "), "web"), "relation": _plain(g("bezug")), "section": section,
                            "on": g("status").strip().lower() not in OFF})
    return out


def read_feeds(text):
    m = re.search(r"^##\s+Feeds\s*$(.*?)(?=^##\s|\Z)", (text or "").replace("\r\n", "\n"), re.M | re.S)
    out = []
    for line in (m.group(1).split("\n") if m else []):
        for u in re.findall(r"(?:https?|webcal)://[^\s)>\]]+", line):
            label = re.sub(r"(?:https?|webcal)://\S+|[*\[\]()<>]", " ", re.sub(r"^\s*[-*+]\s+", "", line))
            out.append({"url": re.sub(r"^webcal:", "https:", u), "name": _plain(label).strip(" :·-")[:80]})
    return out


def plan(news_text, events_text, catalogue=()):
    """What take_over will enter, and what it leaves out. catalogue: [(address, kind)] of the sources work/place knows."""
    kinds, L, left = {u.rstrip("/").casefold(): k for u, k in catalogue}, [], []
    general = {"deine medien", "kunden", "quellen", ""}
    for r in read_news(news_text):
        if not r["url"] or len(r["name"]) < 2:
            left.append("%s (ohne Adresse)" % r["name"])
        elif twin := next((x for x in L if same_url(x["news_url"], r["url"])), None):       # the first row stays and takes what the second one adds
            left.append("%s (Adresse steht doppelt)" % r["name"])
            if r["relation"] and r["relation"].casefold() not in twin["relation"].casefold():
                twin["relation"] = ", ".join(filter(None, (twin["relation"], r["relation"])))
            if r["on"]:
                twin.update(for_news=True, for_overview=True)
        else:
            L.append({"name": free_name(L, r["name"], r["url"]), "news_url": r["url"], "news_kind": r["art"], "relation": r["relation"], "about": "" if r["section"].lower() in general else r["section"],
                      "origin": BY_KIND.get(kinds.get(r["url"].rstrip("/").casefold()), "news"), "calendar_url": "", "for_news": r["on"], "for_overview": r["on"], "for_events": False})
    per_host = lambda rows, f: {h: [x for x in rows if host(x[f]) == h] for h in {host(x[f]) for x in rows}}
    feeds = []
    for f in read_feeds(events_text):
        if any(same_url(x["url"], f["url"]) for x in feeds):
            left.append("%s (Kalender steht doppelt)" % (f["name"] or f["url"]))
        else:
            feeds.append(f)
    at, ev = per_host([x for x in L if host(x["news_url"]) != "news.google.com"], "news_url"), per_host(feeds, "url")
    for f in feeds:
        h = host(f["url"])
        twin = next((x for x in L if f["name"] and x["name"].casefold() == f["name"].casefold()), None) or (at[h][0] if len(at.get(h, [])) == 1 and len(ev[h]) == 1 else None)
        if twin and not twin["calendar_url"]:       # one house with news and dates becomes one source
            twin.update(calendar_url=f["url"], for_events=True)
        else:
            L.append({"name": free_name(L, f["name"] if len(f["name"]) > 1 else h or "Kalender", f["url"]), "news_url": "", "news_kind": "", "relation": "", "about": "", "origin": "events", "calendar_url": f["url"],
                      "for_news": False, "for_overview": False, "for_events": True})
    return L, left


def taken(k):
    return bool(k.db.execute("SELECT 1 FROM meta WHERE k = ?", (DONE,)).fetchone())


def take_over(k, news_text, events_text, catalogue=(), copy=""):
    """Once for each database. All or nothing. Returns the report, None when it was done before."""
    with k.lock, k._tx():
        if taken(k):
            return None
        L, left = plan(news_text, events_text, catalogue)
        new = 0
        for x in L:
            try:
                new += put(k, x, [u for u in foresight_data.USES if x.get(u)])[1]
            except k.Error as ex:
                left.append("%s (%s)" % (x["name"], ex))
        rep = {"when": dt.datetime.now().isoformat(timespec="seconds"), "new": new, "left": left, "copy": copy}
        k.remember(DONE, rep)
        return rep


# ---------------------------------------------------------------- the two notes, written from the database
def _cell(s):
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "\\|").strip()


def table(k):
    out = ["| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
    for s in listing(k):
        if not s["waiting"]:
            uses = ", ".join(n for f, n in USE_NAMES if s[f]) or "aus"
            out.append("| " + " | ".join(_cell(x) for x in (s["name"], s["news_kind"] or ("ics" if s["calendar_url"] else ""), s["news_url"] or s["calendar_url"] or s["website"], s["relation"], uses)) + " |")
    return out


def note_news(k, old):
    """Quellen.md with one table in place of the former ones. Everything else stays, above all the search words."""
    lines, out, i = old.split("\n"), [], 0
    section, marks = "", []                 # marks: headings that had a table below them
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("## "):
            section = len(out)
        if s.startswith("|"):
            j = i
            while j < len(lines) and lines[j].strip().startswith("|"):
                j += 1
            if re.search(r"\|\s*adresse\b", lines[i], re.I):
                if section != "":
                    marks.append(section)
                i = j
                continue
            out += lines[i:j]
            i = j
            continue
        if not s.startswith(("> Diese Tabelle schreibt work/place",) + FORMER):
            out.append(lines[i].replace(INTRO[0], INTRO[1]))
        i += 1
    for at in sorted(set(marks), reverse=True):         # a heading without any text left goes with its table
        end = next((n for n in range(at + 1, len(out)) if out[n].startswith("## ")), len(out))
        if not any(l.strip() for l in out[at + 1:end]):
            del out[at:end]
    words = next((n for n, l in enumerate(out) if re.match(r"##\s+Suchbegriffe\s*$", l)), len(out))
    own = next((n for n, l in enumerate(out) if re.match(r"##\s+Quellen\s*$", l)), None)
    block = ["", NOTE, ""] + table(k) + [""]
    if own is not None:
        end = next((n for n in range(own + 1, len(out)) if out[n].startswith("## ")), len(out))
        rest = [l for l in out[own + 1:end] if l.strip()]
        return "\n".join(out[:own + 1] + block + (rest + [""] if rest else []) + out[end:])
    head = out[:words]
    while head and not head[-1].strip():
        head.pop()
    return "\n".join(head + ["", "## Quellen"] + block + out[words:])


def note_events(k, old):
    """Veranstaltungen.md with the list below "Feeds" written anew. Other text in it stays."""
    lines = old.split("\n")
    at = next((n for n, l in enumerate(lines) if re.match(r"##\s+Feeds\s*$", l)), None)
    feeds = ["- %s: %s%s" % (_cell(s["name"]), s["calendar_url"], "" if s["for_events"] else " (aus)") for s in foresight_data.rows(k, "source") if s["calendar_url"]]
    if at is None:
        return "\n".join(lines).rstrip("\n") + "\n\n## Feeds\n" + "\n".join(["", FEED_NOTE, ""] + feeds + [""]) if feeds else old
    end = next((n for n in range(at + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    rest = [l for l in lines[at + 1:end] if l.strip() and not re.search(r"(?:https?|webcal)://", l) and not l.startswith("> Diese Liste schreibt work/place") and not l.startswith("Kalender-Feeds (ICS) mit Veranstaltungen")]
    return "\n".join(lines[:at + 1] + ["", FEED_NOTE, ""] + feeds + ([""] if feeds else []) + (rest + [""] if rest else []) + lines[end:])
