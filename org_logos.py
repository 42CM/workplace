"""Logos von Kunden und Organisationen (ab 2.26.0).

Ablauf: work/place öffnet die Website der Organisation, sucht dort nach ihrem Logo (find) und zeigt die Funde. Gespeichert wird erst nach
deiner Zustimmung. Es fragt nur die Website selbst, keinen Logo-Dienst: So erfährt kein Dritter, mit wem du arbeitest.
Fremde Bilder kommen nie unverändert in den Ordner: Die Oberfläche zeichnet jedes neu als PNG, save() nimmt nichts anderes an.

Ablage: je Organisation genau eine Datei, System/Logos/<Nummer der Organisation>.png, neben der Datenbank. Der Name ist die feste Nummer,
deshalb übersteht das Logo jedes Umbenennen. Alle Seiten zeigen dieselbe Datei. Ein früheres Logo liegt im Papierkorb.
"""
import base64
import html
import json
import re
import struct
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

import cockpit as c
from quellenvorschlag import oeffentlich

DIR = "System/Logos"
PAGE_MAX, IMAGE_MAX, PNG_MAX = 3_000_000, 1_500_000, 1_500_000
TRY, SHOW = 10, 6           # so viele Bilder abrufen, so viele zeigen
ID = re.compile(r"^org-[0-9a-f]+$")
LOGO = re.compile(r"logo|wappen|wortmarke|bildmarke|signet|brand(?!ing)|emblem", re.I)
OTHER = re.compile(r"partner|sponsor|f(?:oe|ö)rder|funding|kunden|client|customer|referen[cz]|testimonial|facebook|instagram|linkedin|youtube|twitter|xing|mastodon|whatsapp|tiktok|cookie|consent|payment|zertifi|certif|siegel|award|app-?store|google-?play", re.I)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


# ----------------------------------------------------------------------- Abruf
class _Redirects(urllib.request.HTTPRedirectHandler):
    """Jede Weiterleitung einzeln prüfen, damit eine fremde Seite nicht auf Geräte im eigenen Netz zeigt."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not oeffentlich(newurl):
            raise ValueError("Weiterleitung auf eine nicht öffentliche Adresse")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url, limit):
    """(Bytes, Art, endgültige Adresse). Zu große Antworten sind ein Fehler, kein halbes Bild."""
    if not oeffentlich(url):
        raise ValueError("keine öffentliche Adresse")
    req = urllib.request.Request(url, headers={"User-Agent": c.NEWS_UA, "Accept": "text/html,image/svg+xml,image/png,image/*;q=0.8,*/*;q=0.5", "Accept-Language": "de-DE,de;q=0.9"})
    with urllib.request.build_opener(_Redirects).open(req, timeout=12) as r:
        raw = r.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("zu groß")
        return raw, r.headers.get("Content-Type", ""), r.geturl()


def address(website):
    """Adresse aus dem Feld „Website“, auch ohne https:// davor. Leer, wenn es keine ist."""
    w = str(website or "").strip()
    if not w or re.search(r"\s", w):
        return ""
    w = w if re.match(r"^https?://", w, re.I) else "" if re.match(r"^[a-z][a-z0-9+.\-]*:(?!\d)", w, re.I) else "https://" + w
    try:
        return w if "." in (urllib.parse.urlparse(w).hostname or "") else ""
    except ValueError:
        return ""


# ----------------------------------------------------------------------- Seite lesen
class _Page(HTMLParser):
    """Sammelt mögliche Logos: (Punkte, Adresse oder SVG-Text, Fundort). Was im Kopf der Seite steht und Logo heißt, liegt vorn."""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.found, self.open, self.ld, self.svg = base, [], [], None, None

    def add(self, score, src, where):
        src = str(src or "").strip()
        if src.startswith("data:"):
            self.found.append((score, src, where))
        elif src:
            try:
                self.found.append((score, urllib.parse.urljoin(self.base, src), where))
            except ValueError:
                pass

    def around(self, n=5):
        return " ".join(w for _, w in self.open[-n:])

    def score(self, own):
        """Punkte für ein Bild auf der Seite, 0 wenn nichts auf ein Logo hinweist."""
        near, tags = self.around(), {t for t, _ in self.open}
        head = "header" in tags or re.search(r"header|navbar|masthead|kopf", near, re.I)
        if OTHER.search(own) or OTHER.search(near) or not (LOGO.search(own) or LOGO.search(near)):
            return 0
        return 60 + (20 if head else 0) + (10 if LOGO.search(own) else 0) - (25 if "footer" in tags or re.search(r"footer", near, re.I) else 0)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        words = " ".join(a.get(k, "") for k in ("class", "id", "alt", "title", "aria-label"))
        if self.svg is not None:
            self.svg["parts"].append(self.get_starttag_text())
            self.svg["depth"] += tag == "svg"
            return
        if tag == "base" and a.get("href"):
            self.base = urllib.parse.urljoin(self.base, a["href"])
        elif tag == "script" and "ld+json" in a.get("type", ""):
            self.ld = ""
        elif tag == "link":
            rel = a.get("rel", "").lower()
            size = max([int(x) for x in re.findall(r"\d+", a.get("sizes", ""))] or [0])
            if "apple-touch-icon" in rel:
                self.add(45, a.get("href"), "Symbol der Website")
            elif "icon" in rel.split() and "mask-icon" not in rel:
                self.add(42 if ".svg" in a.get("href", "") else 40 if size >= 96 else 25, a.get("href"), "Symbol der Website")
        elif tag == "meta" and (a.get("property") or a.get("name")) in ("og:image", "og:logo", "twitter:image") and LOGO.search(a.get("content", "")):
            self.add(50, a.get("content"), "Vorschaubild der Website")
        elif tag == "img":
            src = next((a[k] for k in ("data-src", "data-lazy-src", "src") if a.get(k) and not a[k].startswith("data:image/gif")), "") or a.get("srcset", "").split(",")[0].strip().split(" ")[0]
            s = self.score(words + " " + ("" if src.startswith("data:") else src))
            if s:
                self.add(s, src, "Kopf der Website" if s >= 80 else "Website")
        elif tag == "svg":
            self.svg = {"parts": [self.get_starttag_text()], "depth": 1, "score": self.score(words)}
        if tag not in VOID and tag != "svg":
            self.open.append((tag, words))

    def handle_startendtag(self, tag, attrs):
        if self.svg is not None:
            self.svg["parts"].append(self.get_starttag_text())
        elif tag != "svg":
            self.handle_starttag(tag, attrs)
            if tag not in VOID and self.open:
                self.open.pop()

    def handle_endtag(self, tag):
        if self.svg is not None:
            self.svg["parts"].append("</%s>" % tag)
            self.svg["depth"] -= tag == "svg"
            if not self.svg["depth"]:
                v, self.svg = self.svg, None
                text = "".join(v["parts"])
                if v["score"] and re.search(r"<(?:path|polygon|text|image|rect|circle)\b", text) and "<use" not in text and len(text) < IMAGE_MAX:
                    if "xmlns=" not in text[:text.find(">")]:
                        text = text.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
                    self.found.append((v["score"], "data:image/svg+xml;base64," + base64.b64encode(text.encode("utf-8")).decode("ascii"), "Kopf der Website" if v["score"] >= 80 else "Website"))
            return
        if tag == "script" and self.ld is not None:
            self.structured(self.ld)
            self.ld = None
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                break

    def handle_data(self, data):
        if self.svg is not None:
            self.svg["parts"].append(html.escape(data, quote=False))
        elif self.ld is not None:
            self.ld += data

    def structured(self, text):
        """Angaben für Suchmaschinen: {"@type": "Organization", "logo": …}. Dort nennt die Organisation ihr Logo selbst."""
        def walk(x, depth=0):
            if depth > 8:
                return
            if isinstance(x, list):
                for y in x:
                    walk(y, depth + 1)
            elif isinstance(x, dict):
                logo = x.get("logo")
                logo = logo[0] if isinstance(logo, list) and logo else logo
                logo = (logo.get("url") or logo.get("contentUrl")) if isinstance(logo, dict) else logo
                if isinstance(logo, str):
                    self.add(85, logo, "Angabe der Website")
                for y in x.values():
                    walk(y, depth + 1)
        try:
            walk(json.loads(text))
        except ValueError:
            pass


def candidates(text, url):
    """Mögliche Logos einer Seite, das wahrscheinlichste zuerst, jede Adresse einmal."""
    p = _Page(url)
    p.feed(text)
    p.close()
    p.add(15, "/favicon.ico", "Symbol der Website")
    out, seen = [], set()
    for s, src, where in sorted(p.found, key=lambda x: -x[0]):
        if src not in seen:
            seen.add(src)
            out.append({"src": src, "from": where, "score": s})
    return out


def kind(raw):
    """Art eines Bildes am Inhalt erkannt, nicht am Namen. Leer, wenn es keines ist."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:4] == b"\0\0\1\0":
        return "image/x-icon"
    head = raw[:3000].lstrip(b"\xef\xbb\xbf \r\n\t").lower()
    return "image/svg+xml" if head.startswith((b"<svg", b"<?xml", b"<!--", b"<!doctype svg")) and b"<svg" in head else ""


def find(website, get=get):
    """Logos auf der Website einer Organisation: {url, found: [{data, from}]}. data ist eine data:-Adresse für die Vorschau."""
    url = address(website)
    if not url:
        raise c.Conflict("Das ist keine Internetadresse")
    page = None
    for u in [url] + (["http://" + url[8:]] if url.startswith("https://") and not re.match(r"^https?://", str(website).strip(), re.I) else []):
        try:
            page = get(u, PAGE_MAX)
            break
        except Exception:      # nicht erreichbar, gesperrt, zu groß: für den Nutzer dasselbe
            continue
    if page is None:
        raise c.Conflict("Die Website antwortet nicht")
    raw, ctype, final = page
    m = re.search(r"charset=[\"']?([\w-]+)", ctype) or re.search(r"<meta[^>]+charset=[\"']?([\w-]+)", raw[:3000].decode("latin-1"), re.I)
    try:
        text = raw.decode(m.group(1) if m else "utf-8", errors="replace")
    except LookupError:
        text = raw.decode("utf-8", errors="replace")

    def load(x):
        try:
            if x["src"].startswith("data:"):
                head, _, body = x["src"].partition(",")
                img = base64.b64decode(urllib.parse.unquote(body)) if head.endswith(";base64") else urllib.parse.unquote(body).encode("utf-8")
            else:
                img = get(x["src"], IMAGE_MAX)[0]
        except Exception:      # ein Bild, das nicht lädt, fällt weg, die übrigen bleiben
            return None
        k = kind(img)
        return {"data": "data:%s;base64,%s" % (k, base64.b64encode(img).decode("ascii")), "from": x["from"]} if k else None
    with ThreadPoolExecutor(5) as ex:
        loaded = [x for x in ex.map(load, candidates(text, final)[:TRY]) if x]
    out = []
    for x in loaded:
        if all(x["data"] != y["data"] for y in out):
            out.append(x)
    return {"url": final, "found": out[:SHOW]}


# ----------------------------------------------------------------------- Ablage
def png_bytes(data):
    """Inhalt einer data:-Adresse, wenn es ein PNG in erlaubter Größe ist."""
    m = re.match(r"^data:image/png;base64,([A-Za-z0-9+/=]+)$", str(data or ""))
    if not m or len(data) > PNG_MAX * 4 / 3 + 30:
        raise c.Conflict("Logo bitte als PNG, höchstens etwa 1,5 MB")
    try:
        raw = base64.b64decode(m.group(1), validate=True)
    except ValueError:
        raise c.Conflict("Logo bitte als PNG, höchstens etwa 1,5 MB")
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise c.Conflict("Das ist kein PNG-Bild")
    return raw


def path(vault, oid):
    if not ID.match(str(oid or "")):
        raise c.Conflict("Ungültige Angabe")
    return vault / DIR / (oid + ".png")


def stamp(f):
    """[Kennung für die Bildadresse, Breite geteilt durch Höhe] einer Logodatei, None wenn sie fehlt oder kein PNG ist."""
    try:
        with open(f, "rb") as h:
            head = h.read(24)
        w, h_ = struct.unpack(">II", head[16:24])
        return [f.stat().st_mtime_ns // 1_000_000, round(w / h_, 2)] if head.startswith(b"\x89PNG") and w and h_ else None
    except (OSError, struct.error):
        return None


def stamps(vault):
    """{Nummer der Organisation: stamp}, bei jedem Aufruf aus dem Ordner gelesen."""
    d = vault / DIR
    try:
        L = [f for f in d.iterdir() if f.suffix == ".png" and ID.match(f.stem)]
    except OSError:
        return {}
    return {f.stem: s for f, s in ((f, stamp(f)) for f in L) if s}
