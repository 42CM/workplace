"""Daily summary of the general news (UI: „Heute“ › News): the most important topics of the last days.

The AI gets headlines and teasers of the reports and nothing else: no tools, no notes, no client names from the database.
It answers with one line of JSON. Every topic has to name the reports it is based on, a topic without a known report is dropped.
Stored are the topics and the ids of their reports (data/news-summary.json). The reports themselves stay in data/news.json.
A lost file does no harm, the next morning writes a new one.
"""
import datetime as dt
import json
import re

import cockpit as c
from plan_ai import TOOLS  # noqa: F401  the same lock: no files, no web

NAME = "newssummary"                # job in server.ROUTINES and order in routinen/newssummary.md
FILE = c.DATA_DIR / "data" / "news-summary.json"
DAYS, KEEP = 5, 7                   # days that are summarised; after KEEP days without a new one „Heute“ shows the latest reports again
MAX_REPORTS, MAX_TOPICS = 80, 4
MARK = "NEWS-THEMEN:"


def one_line(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def select(items, today):
    """Reports of the last days, newest first."""
    since = (today - dt.timedelta(days=DAYS - 1)).isoformat()
    L = [n for n in items or [] if n.get("id") and n.get("title") and since <= str(n.get("date") or "")[:10] <= today.isoformat()]
    return sorted(L, key=lambda n: str(n["date"]), reverse=True)[:MAX_REPORTS]


def nothing_new(items, today, old):
    """True when there is nothing to summarise: no report at all or none that arrived after the last summary."""
    L = select(items, today)
    at = str((old or {}).get("at") or "")
    return not L or bool(at) and all(str(n.get("first_seen") or n["date"])[:16] <= at for n in L)


def reports_text(L):
    return "\n".join("%d. %s | %s | %s%s" % (i, str(n["date"])[:10], one_line(n.get("via") or n.get("source"), 60), one_line(n["title"], 200),
                                            " | " + one_line(n["summary"], 280) if n.get("summary") else "") for i, n in enumerate(L, 1))


def parse(text, L):
    """Topics from the answer, or None when it cannot be read. Numbers are replaced by the ids of the reports that were sent."""
    found = None
    for m in re.finditer(re.escape(MARK) + r"\s*(\[.*\])", text or ""):
        try:
            found = json.loads(m.group(1))
        except ValueError:
            continue
    if not isinstance(found, list):
        return None
    out = []
    for x in found:
        if not isinstance(x, dict):
            continue
        nrs = x.get("meldungen") if isinstance(x.get("meldungen"), list) else []
        ids = list(dict.fromkeys(L[n - 1]["id"] for n in nrs if type(n) is int and 1 <= n <= len(L)))
        name, said = one_line(x.get("thema"), 40), one_line(x.get("text"), 260)
        if ids and name and said:
            out.append({"name": name, "text": said, "reports": ids})
    return out[:MAX_TOPICS]


def load():
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("topics"), list) else None
    except (OSError, ValueError):
        return None


def save(topics, L, now):
    days = [str(n["date"])[:10] for n in L]
    d = {"at": now.isoformat(timespec="minutes"), "from": min(days), "to": max(days), "topics": topics}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    c.safe_replace(tmp, FILE)
    return d


def view(d, items, today):
    """What „Heute“ shows: topics whose reports still exist, with the position of each report in items. None when the summary is missing or old."""
    if not d or str(d.get("at") or "")[:10] < (today - dt.timedelta(days=KEEP)).isoformat():
        return None
    ix = {n.get("id"): i for i, n in enumerate(items)}
    topics = [{"name": t.get("name") or "", "text": t.get("text") or "", "src": [ix[r] for r in t.get("reports") or [] if r in ix]} for t in d["topics"] if isinstance(t, dict)]
    topics = [t for t in topics if t["src"]]
    return {"at": d["at"], "from": d.get("from") or "", "to": d.get("to") or "", "topics": topics} if topics else None
