"""Prüft jede Quelle des Themenkatalogs (web/fields.json): antwortet sie, gibt es einen Feed, ist er aktuell?

   python werkzeuge/check_sources.py [--write]      # --write trägt gefundene Feed-Adressen in den Katalog ein

Braucht Internet. Auf GitHub läuft die Prüfung jeden Monat (.github/workflows/sources.yml).
"""
import datetime as dt
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cockpit as c  # noqa: E402

FILE = ROOT / "web" / "fields.json"
# Viele Seiten nennen ihren Feed nicht im Kopf der Seite. Dann werden die üblichen Adressen probiert.
PATHS = ("feed/", "feed", "rss", "rss.xml", "feed.xml", "feed.rss", "rss/news.xml", "rss/news", "rss/all.xml", "rss/feed.xml", "atom.xml", "index.xml",
         "news/feed", "news/rss.xml", "aktuelles/feed", "rss/nachrichten.xml", "rss/allethemen.xml", "contentexport/feed/schlagzeilen", "?type=9818", "?type=100")
KNOWN = {"https://www.golem.de/": "https://rss.golem.de/rss.php?feed=RSS2.0", "https://www.heise.de/": "https://www.heise.de/rss/heise-atom.xml",
         "https://www.pharmazeutische-zeitung.de/": "https://www.pharmazeutische-zeitung.de/fileadmin/rss/pz_online_nachrichten.php",
         "https://www.kfw.de/": "https://www.kfw.de/stories/feed.xml"}
MAX_AGE = 120        # Tage: Ein Feed ohne neuere Meldung gilt als eingeschlafen


def guess(url):
    """Probiert übliche Feed-Adressen und gibt die erste zurück, die Meldungen liefert."""
    root = "/".join(url.split("/")[:3]) + "/"
    for f in ([KNOWN[url]] if url in KNOWN else []) + [b + x for b in dict.fromkeys((url.rstrip("/") + "/", root)) for x in PATHS]:
        try:
            text, ctype, _ = c.http_get(f)
            if c.is_feed(text, ctype) and c.parse_news_feed(text):
                return f
        except Exception:
            continue
    return ""


def check(url):
    """Gibt (Zustand, Feed-Adresse, Zahl der Meldungen, neueste Meldung, Hinweis) zurück."""
    try:
        text, ctype, final = c.http_get(url)
        feed = url if c.is_feed(text, ctype) else c.discover_feed(final, text) or guess(url)
        if not feed:
            return "page", "", 0, "", final if final != url else ""
        if feed != url:
            text, ctype, _ = c.http_get(feed)
        items = c.parse_news_feed(text)
        newest = max((str(i.get("date") or "")[:10] for i in items), default="")
        old = newest and newest < (dt.date.today() - dt.timedelta(days=MAX_AGE)).isoformat()
        return ("empty" if not items else "old" if old else "feed"), feed, len(items), newest, (items[0]["title"][:70] if items else "")
    except Exception as ex:
        return "error", "", 0, "", str(ex)[:90]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads(FILE.read_text(encoding="utf-8"))
    urls = sorted({s["url"] for f in data["fields"] for s in f["sources"]})
    with ThreadPoolExecutor(16) as ex:
        res = dict(zip(urls, ex.map(check, urls)))
    for u in urls:
        print("\t".join([res[u][0], u] + [str(x) for x in res[u][1:]]))
    if "--write" in sys.argv:
        for f in data["fields"]:
            for s in f["sources"]:
                st, feed = res[s["url"]][:2]
                if st == "feed":
                    s.update(url=feed, type="rss")
        FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    n = {k: sum(1 for r in res.values() if r[0] == k) for k in ("feed", "page", "old", "empty", "error")}
    print(", ".join("%s: %d" % x for x in n.items()))
    # Einzelne Aussetzer sind normal. Erst wenn viele Feeds ausfallen, soll die Prüfung rot werden.
    feeds = [s["url"] for f in data["fields"] for s in f["sources"] if s["type"] == "rss"]
    bad = sorted({u for u in feeds if res.get(u, ("feed",))[0] in ("error", "old", "empty")})
    if bad:
        print("Feeds ohne aktuelle Meldungen:", *bad, sep="\n  ")
    return 1 if len(bad) > 5 else 0


if __name__ == "__main__":
    sys.exit(main())
