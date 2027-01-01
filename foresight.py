"""Foresight: compares a topic in the work of the user with what studies say about clients, market and research. Calculates only, stores nothing
in the database and never writes to the vault.

- Own state: counted from projects and notes. It shows documented activity, not quality. The periods are windows of twelve months that end
  today, so a new year does not start at zero.
- Research: share of all journal articles in OpenAlex. Only the search words of a topic are sent, no notes and no names.
- Outlook: damped trend in logits. The width comes from the errors of the same calculation on 432 finished series (internet, broadband,
  computers). It held the true value in 83 percent of the cases after four years. Fewer than five years give no outlook.
- Own state and research are never projected.
"""
import datetime as dt
import json
import math
import random
import re
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

import analyse
import bilanz
import cockpit as c

PERIODS = 5                                     # windows of twelve months, the last one ends today
MENTIONS = 3                                    # so often a word has to stand in a project before the project counts
STRONGEST = 3                                   # or the topic is one of the strongest in the text
DEPTH = ((20, 100), (10, 80), (4, 60), (2, 40), (1, 20))      # projects so far: points
FLOOR = 3                                       # the strongest topic of a period counts as at least so many projects
MEASURES = ("depth", "practice", "sharing", "demand")
WEIGHTS = {"depth": 40, "practice": 40, "sharing": 20, "demand": 0}
TALK = re.compile(r"vortrag|präsentation|keynote|fachartikel|fachbeitrag|impuls|presentation|article|talk\b", re.I)
RELEVANCE = ("now", "gap", "watch", "quiet", "open")
SHARE_NEEDED, GROWING, MIN_WORKS = .12, 1.5, 20
CACHE = c.DATA_DIR / "data" / "foresight.json"
KEEP_DAYS, PER_RUN = 30, 40                     # OpenAlex without an account allows about 100 searches a day
API = "https://api.openalex.org/works?filter=%stype:article,primary_location.source.is_core:true&group_by=publication_year"
DAMPING, MIN_YEARS = .8, 5
# errors in logits after 1 to 5 years: 5, 25, 50, 75 and 95 percent
ERRORS = ((-.29, -.06, .01, .06, .29), (-.48, -.09, .02, .14, .49), (-.67, -.11, .05, .24, .70), (-.75, -.10, .10, .36, .96), (-.85, -.10, .16, .50, 1.14))


# ---------------------------------------------------------------- own state
def period(date, today):
    """Index of the window a date belongs to, 0 is the oldest. None: before the first window or in the future."""
    days = (today - dt.date.fromisoformat(date)).days
    i = PERIODS - 1 - int(days // 365.25)
    return i if days >= 0 and i >= 0 else None


def _key(rel):
    """Folder that stands for one project or piece of work: Projekte/<Kunde>/<Projekt>, elsewhere <Bereich>/<Ordner>."""
    parts = rel.split("/")[:-1]
    deep = 3 if rel.startswith(c.PATHS["projects"] + "/") else 2
    return "/".join(parts[:deep]) if len(parts) >= deep else ""


def read_work(vault, demand=()):
    """(units, daily notes). demand: pairs (path of the project note, date of an offer or order). Private folders and projects stay out."""
    vault, units, days, closed = Path(vault), {}, [], set()
    skip = tuple(c.PATHS[k] + "/" for k in ("cockpit", "inbox"))
    for p, rel, mt in analyse._scan(vault):
        if rel.startswith(skip) or any(x.casefold().startswith("privat") for x in rel.split("/")[:-1]):
            continue
        fm, body = c.frontmatter(c.read(p))
        if rel.startswith(c.PATHS["daily"] + "/"):
            days.append(body)
            continue
        key = _key(rel)
        if not key:
            continue
        if str(fm.get("kennzeichen") or "").strip().casefold() == "privat":
            closed.add(key)
            continue
        u = units.setdefault(key, {"id": key, "title": key.split("/")[-1], "texts": [], "dates": set(), "changed": 0, "talks": set(), "demand": set()})
        date = bilanz.fest(fm, p.stem)
        u["texts"].append(p.stem + "\n" + body)
        u["changed"] = max(u["changed"], mt)
        if date:
            u["dates"].add(date)
        if TALK.search(p.stem):
            u["talks"].add(date or dt.date.fromtimestamp(mt).isoformat())
    for path, date in demand:
        if date and _key(path) in units:
            units[_key(path)]["demand"].add(date)
    out = [u for k, u in sorted(units.items()) if k not in closed]
    for u in out:
        u["text"] = "\n".join(u.pop("texts"))
        u["dates"] = u["dates"] or {dt.date.fromtimestamp(u["changed"]).isoformat()}      # no note carries a date: the last change
    return out, days


def _mentions(word, texts):
    """How often a word stands in the texts (as written, in small letters). Same rule as for news: the start of a word, abbreviations as a whole."""
    exact = c.term_exact(word)
    text, w, whole, n, i = texts[0 if exact else 1], word if exact else word.casefold(), exact or len(word) <= 5, 0, 0
    while True:
        i = text.find(w, i)
        if i < 0:
            return n
        j = i + len(w)
        if not (i and _letter(text[i - 1])) and not (whole and j < len(text) and _letter(text[j])):
            n += 1
        i = j


def _letter(x):
    return x.isalnum() or x == "_"


def _hits(words, texts):
    """„A + B“ counts as often as the rarer of the two."""
    return sum(min((_mentions(p.strip(), texts) for p in re.split(r"\s\+\s", w) if p.strip()), default=0) for w in words if w.strip())


def count(units, days, topics, today):
    """topics: [{"id", "words", "subs": [{"id", "words"}]}]. Gives per topic the projects per window and so far, per subtopic the current ones."""
    rx = {t["id"]: t["words"] for t in topics}
    both = lambda x: (x, x.casefold())
    days, heads, bodies = [both(d) for d in days], [both(u["title"]) for u in units], [both(u["text"]) for u in units]
    out = {t["id"]: {"projects": [0] * PERIODS, "sofar": [0] * PERIODS, "sharing": [0] * PERIODS, "demand": [0] * PERIODS, "current": 0,
                     "days": sum(1 for d in days if _hits(rx[t["id"]], d)), "subs": {}} for t in topics}
    wins = [{w for w in (period(d, today) for d in u["dates"]) if w is not None} for u in units]
    now = [bool(w & {PERIODS - 1, PERIODS - 2}) for w in wins]                # current: something happened in the last two years
    for i, (u, win) in enumerate(zip(units, wins)):
        n = {t["id"]: _hits(rx[t["id"]], bodies[i]) for t in topics}
        top = {t for t, k in sorted(n.items(), key=lambda x: (-x[1], str(x[0])))[:STRONGEST] if k >= MENTIONS}
        top |= {t for t in n if _hits(rx[t], heads[i])}
        dated = [d for d in u["dates"] if dt.date.fromisoformat(d) <= today]
        first = (min(w for w in win) if win else None) if all(period(d, today) is not None for d in dated) else 0      # older than all windows: known from the start
        for t in top:
            for w in win:
                out[t]["projects"][w] += 1
            for w in range(first, PERIODS) if first is not None and dated else ():
                out[t]["sofar"][w] += 1
            for name, dates in (("sharing", u["talks"]), ("demand", u["demand"])):
                for w in {period(d, today) for d in dates} - {None}:
                    out[t][name][w] += 1
    for t in topics:
        for s in t.get("subs") or []:
            out[t["id"]]["subs"][s["id"]] = {"current": sum(1 for x, on in zip(bodies, now) if on and _hits(s["words"], x) >= MENTIONS),
                                             "days": sum(1 for d in days if _hits(s["words"], d))}
        out[t["id"]]["current"] = sum(1 for h, x, on in zip(heads, bodies, now) if on and (_hits(t["words"], h) or _hits(t["words"], x) >= MENTIONS))
    return {"topics": out, "current": sum(now)}


def measures(counted):
    """Every measure from 0 to 100 per topic and window. 100 is the strongest topic of the window, for depth a fixed scale."""
    T = counted["topics"]
    best = {m: [max([FLOOR] + [x[m][w] for x in T.values()]) for w in range(PERIODS)] for m in ("projects", "sharing", "demand")}
    part = lambda x, m: [100 * x[m][w] / best[m][w] for w in range(PERIODS)]
    return {t: {"depth": [next((p for n, p in DEPTH if x["sofar"][w] >= n), 0) for w in range(PERIODS)], "practice": part(x, "projects"),
                "sharing": part(x, "sharing"), "demand": part(x, "demand")} for t, x in T.items()}


def score(m, weights=None):
    """Weighted value per window, 0 to 100. Without any weight there is no value."""
    w = {k: max(0, (WEIGHTS if weights is None else weights).get(k, 0)) for k in MEASURES}
    total = sum(w.values())
    return [sum(w[k] * m[k][i] for k in MEASURES) / total for i in range(PERIODS)] if total else None


def score_range(m, weights=None, tries=400):
    """(low, high) of today's value if every weight were up to half smaller or larger: shows how much a proposal hangs on the weights."""
    weights, rnd = WEIGHTS if weights is None else weights, random.Random(7)
    v = sorted(s[-1] for s in (score(m, {k: x * rnd.uniform(.5, 1.5) for k, x in weights.items()}) for _ in range(tries)) if s)
    return (round(v[tries // 20]), round(v[-tries // 20 - 1])) if v else None


def threshold(current):
    """So many current projects make a subtopic part of the user's work: 8 of 67, at least 2."""
    return max(2, round(SHARE_NEEDED * current))


def relevance(mine, current, study, growth):
    """mine: current projects with the subtopic, None if not counted yet. study: one about the clients is confirmed. growth: see growth()."""
    if mine is None:
        return "open"
    if study:
        return "now" if mine >= threshold(current) else "gap"
    return "watch" if growth is not None and growth >= GROWING else "quiet"


def advice(value, projects, study, need, asked=False):
    """Proposal for a topic. value: today's score, projects: per window, study: one about the clients, need: it shows a need, asked: there are requests."""
    best = max(projects[:-1])
    if best >= 4 and projects[-1] < best / 2:
        return "let_go"
    if not study:
        return "ask_first"
    if need:
        return "extend" if value < 60 else "offer" if asked else "check_offer"
    return "deepen" if value >= 60 else "watch"


# ---------------------------------------------------------------- research
def _fetch(query):
    """{year: number of journal articles}. query "" counts all of them."""
    url = API % ("title_and_abstract.search:%s," % quote(query.replace(",", " ")) if query else "")
    with urlopen(Request(url, headers={"User-Agent": "workplace-app"}), timeout=30) as r:
        return {str(g["key"]): int(g["count"]) for g in json.loads(r.read(3_000_000).decode("utf-8"))["group_by"]}


def _cache():
    try:
        d = json.loads(CACHE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def research(queries, fetch=_fetch, now=None, load=True):
    """{query: {year: articles}}, "" holds all articles. Asks OpenAlex only for what is missing or older than 30 days and stops at the first
    error: then the old numbers stay. load=False reads the cache only."""
    now, have, asked, error = now or time.time(), _cache(), 0, ""
    want = list(dict.fromkeys([""] + [" ".join(q.split()) for q in queries if q.strip()]))
    for q in want if load else ():
        if asked >= PER_RUN:
            break
        if now - have.get(q, {}).get("at", 0) < KEEP_DAYS * 86400:
            continue
        try:
            have[q] = {"at": now, "years": fetch(q)}
            asked += 1
        except (OSError, ValueError, KeyError) as ex:
            error = "Die Forschungszahlen ließen sich nicht laden (%s)." % type(ex).__name__
            break
    if asked:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        c.write_text(CACHE, json.dumps(have, ensure_ascii=False), False)
    return {"years": {q: have[q]["years"] for q in want if q in have}, "missing": [q for q in want if q not in have], "error": error}


def share(years, total, today):
    """[(year, articles per million)] of the last eleven years. The running year and the one before are not complete."""
    return [(y, round(1e6 * years.get(str(y), 0) / total[str(y)], 1)) for y in range(today.year - 11, today.year + 1) if total.get(str(y))]


def growth(years, total, today):
    """How many times larger the share is than three years before. Compares complete years only, None with too few articles."""
    b = today.year - 2
    a, new, old = b - 3, years.get(str(b), 0), years.get(str(b - 3), 0)
    if new < MIN_WORKS or not total.get(str(a)) or not total.get(str(b)):
        return None
    return (new / total[str(b)]) / (max(old, 1) / total[str(a)])


# ---------------------------------------------------------------- outlook
def _logit(v):
    v = min(max(v, .5), 99.5) / 100
    return math.log(v / (1 - v))


def _percent(x):
    return 100 / (1 + math.exp(-x))


def _middle(points, ahead):
    p = [(y, _logit(v)) for y, v in points]
    step = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(p, p[1:])][-2:]
    return p[-1][1] + sum(step) / len(step) * sum(DAMPING ** i for i in range(1, ahead + 1))


def outlook(points, until):
    """points: [(year, percent)] of ONE study that asks the same every time. Gives {year: (low, inner low, middle, inner high, high)}, {} with
    fewer than five years. Never further than the five years that were tested."""
    points = sorted(points)
    if len(points) < MIN_YEARS or len({y for y, _ in points}) < len(points):
        return {}
    last, out = points[-1][0], {}
    for year in range(last + 1, min(until, last + len(ERRORS)) + 1):
        m, e = _middle(points, year - last), ERRORS[year - last - 1]
        out[year] = tuple(round(_percent(m + x), 1) for x in (e[0], e[1], 0, e[3], e[4]))
    return out


def _at(points, year):
    points = sorted(points)
    if year <= points[0][0]:
        return points[0][1]
    for a, b in zip(points, points[1:]):
        if year <= b[0]:
            return a[1] + (b[1] - a[1]) * (year - a[0]) / (b[0] - a[0])
    return points[-1][1]


def market(series, until):
    """series: {study: [(year, percent)]} that ask the same question. One common span: the longest series carries the trend, every other one
    keeps its distance to it. They are never joined to one line."""
    series = {s: sorted(p) for s, p in series.items() if p}
    lead = max(series, key=lambda s: len(series[s]), default=None)
    base = outlook(series[lead], until) if lead else {}
    gaps = [_logit(p[-1][1]) - _logit(_at(series[lead], p[-1][0])) for s, p in series.items()]
    span = {}
    for year, v in base.items():
        rows = [[_percent(_logit(x) + g) for x in v] for g in gaps]
        col = list(zip(*rows))
        span[year] = tuple(round(x, 1) for x in (min(col[0]), min(col[1]), sum(col[2]) / len(rows), max(col[3]), max(col[4])))
    return {"lead": lead, "years": span}


def clients_outlook(point, lead, until):
    """Assumption, not a measurement: the clients move as fast as the market. point: (year, percent) of the client study, lead: series of the
    market with the same question."""
    base, gap = outlook(lead, until), _logit(point[1]) - _logit(_at(lead, point[0]))
    return {y: round(_percent(_logit(v[2]) + gap), 1) for y, v in base.items() if y > point[0]}


def backtest(points):
    """The same calculation on its own past: [(year, low, middle, high, measured)], from three known years on."""
    points, out = sorted(points), []
    for i in range(3, len(points)):
        ahead = points[i][0] - points[i - 1][0]
        if ahead <= len(ERRORS):
            m, e = _middle(points[:i], ahead), ERRORS[ahead - 1]
            out.append((points[i][0], round(_percent(m + e[0]), 1), round(_percent(m), 1), round(_percent(m + e[4]), 1), points[i][1]))
    return out
