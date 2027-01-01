"""Workplace unterwegs: Handy-App über die eigene Webadresse, Ende-zu-Ende verschlüsselt (ab 2.0.70).

Aufbau
- Auf dem Webspace liegen die Handy-App (Ordner „unterwegs/“ im Programm) und ein kleines PHP-Skript als Briefkasten.
- Workplace verschlüsselt eine knappe Tagesansicht (nächster Termin, Termine, Aufgaben, Vorschläge, News und Events) je Handy mit
  dessen eigenem Schlüssel und legt sie in den Briefkasten. Diktate, Häkchen und Antworten vom Handy kommen
  verschlüsselt zurück und werden hier entschlüsselt und verarbeitet.
- Der Webspace sieht nur unlesbare Pakete. Schlüssel liegen nur hier (Datei unterwegs.json im Datenordner) und
  auf dem gekoppelten Handy (nicht auslesbar im Browser-Speicher der Handy-App).

Kopplung: Workplace zeigt einen Code (und einen QR-Code mit Link). Aus dem Code leitet das Handy einen Entschlüsselungs-
schlüssel und einen Nachweis ab (PBKDF2). Der Briefkasten hält 15 Minuten lang nur den verschlüsselten Geräteschlüssel
und den Prüfwert des Nachweises. Danach legt das Handy einen Passkey an (Face ID, Fingerabdruck oder Gerätecode).

Format eines Pakets: Base64url( 0x01 | 12 Byte Nonce | AES-256-GCM(Klartext) ), zusätzliche Daten
„workplace-unterwegs/v1/<art>/<gerät>“. Dieselbe Rechnung steht in unterwegs/app.js.
"""
import base64
import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import tasks

V = 5      # 2: Woche, Termin-Details, Projekte, Kunden, Tageshinweis (ab 2.0.75); 3: Personen (ab 2.0.90); 4: Vorschläge mit Art, Horizont (ab 2.19.0); 5: Projekte mit Gründen, Favoriten, Aufgaben und Verlauf (ab 2.30.0)
AAD = "workplace-unterwegs/v1/"
ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"      # 32 Zeichen, ohne 0/O und 1/I
PBKDF2_ITER = 210_000
KOPPELN_MIN = 15
WEB_DATEIEN = ("index.html", "app.js", "app.css", "sw.js", "manifest.webmanifest", "api.php", "robots.txt",
               "icon-192.png", "icon-512.png", "apple-touch-icon.png", "daten/.htaccess")


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def b64u_dec(s: str) -> bytes:
    s = str(s or "")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _aead():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as ex:
        raise RuntimeError("Verschlüsselung fehlt (Paket „cryptography“). Bitte die Installation erneut ausführen.") from ex
    return AESGCM


def verschluesseln(key: bytes, art: str, geraet: str, data: bytes) -> str:
    nonce = os.urandom(12)
    ct = _aead()(key).encrypt(nonce, data, (AAD + art + "/" + geraet).encode())
    return b64u(b"\x01" + nonce + ct)


def entschluesseln(key: bytes, art: str, geraet: str, blob: str) -> bytes:
    raw = b64u_dec(blob)
    if len(raw) < 30 or raw[0] != 1:
        raise ValueError("Unbekanntes Paketformat")
    return _aead()(key).decrypt(raw[1:13], raw[13:], (AAD + art + "/" + geraet).encode())


# ---------------------------------------------------------------- Kopplung
def code_neu():
    raw = "".join(secrets.choice(ALPHA) for _ in range(16))
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def code_norm(code):
    return re.sub(r"[^A-Z0-9]", "", str(code or "").upper())


def code_ableiten(code):
    """Code → (Steckplatz, Schlüssel zum Auspacken, Nachweis). Gleiche Rechnung wie in app.js."""
    n = code_norm(code)
    if len(n) != 16 or any(ch not in ALPHA for ch in n):
        raise ValueError("Code ungültig")
    slot, geheim = n[:4], n[4:]
    dk = hashlib.pbkdf2_hmac("sha256", geheim.encode(), (AAD + "kopplung/" + slot).encode(), PBKDF2_ITER, 64)
    return slot, dk[:32], dk[32:]


def koppel_paket(code, geraet, key, name, url):
    slot, wrap, nachweis = code_ableiten(code)
    inhalt = json.dumps({"geraet": geraet, "schluessel": b64u(key), "name": name, "url": url}).encode()
    return slot, verschluesseln(wrap, "kopplung", slot, inhalt), hashlib.sha256(nachweis).hexdigest()


def qr_svg(text):
    import segno
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", scale=6, border=4, dark="#000000", light="#ffffff", xmldecl=False, svgns=True, omitsize=True)
    return buf.getvalue().decode("utf-8")


# ---------------------------------------------------------------- Ablage am PC
class Ablage:
    """unterwegs.json im Datenordner: Zugangsschlüssel des PCs und Schlüssel der gekoppelten Handys."""

    def __init__(self, data_dir: Path):
        self.p = Path(data_dir) / "unterwegs.json"

    def lies(self):
        try:
            d = json.loads(self.p.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def schreib(self, d):
        self.p.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.p)
        try:
            os.chmod(self.p, 0o600)
        except OSError:
            pass

    def token(self):
        d = self.lies()
        if not d.get("pc_token"):
            d["pc_token"] = b64u(secrets.token_bytes(32))
            self.schreib(d)
        return d["pc_token"]

    def geraete(self):
        return dict(self.lies().get("geraete") or {})

    def geraet_neu(self, name):
        d = self.lies()
        gid = secrets.token_hex(8)
        key = secrets.token_bytes(32)
        d.setdefault("geraete", {})[gid] = {"name": name, "schluessel": b64u(key), "seit": dt.datetime.now().isoformat(timespec="minutes"),
                                            "gekoppelt": False}
        self.schreib(d)
        return gid, key

    def geraet_setzen(self, gid, **kw):
        d = self.lies()
        if gid in (d.get("geraete") or {}):
            d["geraete"][gid].update(kw)
            self.schreib(d)

    def geraet_weg(self, gid):
        d = self.lies()
        (d.get("geraete") or {}).pop(gid, None)
        self.schreib(d)

    def angenommen(self, kennung):
        """Kennung einer schon übernommenen Nachricht: Das Handy sendet erneut, wenn nur die Antwort verloren ging."""
        return kennung in (self.lies().get("angenommen") or [])

    def annehmen(self, kennung):
        d = self.lies()
        d["angenommen"] = ((d.get("angenommen") or []) + [kennung])[-2000:]
        self.schreib(d)

    def schluessel(self, gid):
        g = self.geraete().get(gid)
        return b64u_dec(g["schluessel"]) if g else None


# ---------------------------------------------------------------- Webadresse und Verbindung
def url_norm(url):
    """Nur https und nur die Adresse ohne Pfad, z. B. https://unterwegs.example.org"""
    u = str(url or "").strip().rstrip("/")
    if not u:
        return ""
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    p = urllib.parse.urlparse(u)
    host = (p.hostname or "").lower()
    if p.scheme.lower() != "https" or not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", host) or (p.path not in ("", "/")) or p.query:
        raise ValueError("Bitte nur die Adresse mit https angeben, ohne Unterordner, z. B. https://unterwegs.example.org")
    return "https://" + host + (":%d" % p.port if p.port else "")


def host_von(url):
    return urllib.parse.urlparse(url).netloc.lower()


class Fehler(Exception):
    pass


def aufruf(url, a, body=None, token="", timeout=25):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    h = {"Content-Type": "application/json", "X-Workplace": "1", "User-Agent": "Workplace-PC", "Accept": "application/json"}
    if token:
        h["X-Workplace-PC"] = token
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url.rstrip("/") + "/api.php?a=" + a, data=data, headers=h, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as ex:
        txt = ex.read().decode("utf-8", "replace")
        try:
            j = json.loads(txt)
            raise Fehler(j.get("fehler") or "Fehler %d" % ex.code) from None
        except ValueError:
            raise Fehler("Der Webspace antwortet mit Fehler %d. Liegen die Dateien im richtigen Ordner?" % ex.code) from None
    except urllib.error.URLError as ex:
        raise Fehler("Keine Verbindung zu %s (%s)" % (host_von(url), getattr(ex, "reason", ex))) from None
    try:
        j = json.loads(txt)
    except ValueError:
        raise Fehler("Unerwartete Antwort vom Webspace. Ist PHP aktiv und die Datei api.php hochgeladen?") from None
    if not j.get("ok"):
        raise Fehler(j.get("fehler") or "Unbekannter Fehler")
    return j


# ---------------------------------------------------------------- Paket für den Webspace
def htaccess(host):
    rx = re.escape(host.split(":")[0])
    return f"""# Workplace unterwegs. Von Workplace erzeugt, gilt nur für diesen Ordner.
DirectoryIndex index.html
<IfModule mod_rewrite.c>
RewriteEngine On
RewriteCond %{{HTTPS}} off
RewriteCond %{{HTTP:X-Forwarded-Proto}} !https
RewriteRule ^ https://{host}%{{REQUEST_URI}} [R=301,L]
# Nur über die eigene Adresse, nicht über die Hauptdomain des Webspace
RewriteCond %{{HTTP_HOST}} !^{rx}$ [NC]
RewriteRule ^ - [F]
RewriteRule ^daten(/|$) - [F]
RewriteCond %{{HTTP:Authorization}} .
RewriteRule .* - [E=HTTP_AUTHORIZATION:%{{HTTP:Authorization}}]
</IfModule>
<FilesMatch "^(konfig\\.php|.*\\.(json|bin|lock|tmp))$">
Require all denied
</FilesMatch>
<IfModule mod_headers.c>
Header always set Strict-Transport-Security "max-age=31536000"
Header always set X-Frame-Options "DENY"
Header always set X-Content-Type-Options "nosniff"
Header always set Referrer-Policy "no-referrer"
Header always set Permissions-Policy "camera=(), geolocation=(), microphone=(self)"
Header always set X-Robots-Tag "noindex, nofollow"
Header always set Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
<FilesMatch "\\.(html|js|css|webmanifest)$">
Header set Cache-Control "no-cache"
</FilesMatch>
</IfModule>
"""


def konfig_php(host, token):
    return ("<?php\n// Von Workplace erzeugt. Enthält nur den Prüfwert des Zugangsschlüssels, nicht den Schlüssel selbst.\n"
            "return ['host' => %s, 'pc_pruefwert' => '%s', 'erstellt' => '%s'];\n"
            % (json.dumps(host), hashlib.sha256(token.encode()).hexdigest(), dt.date.today().isoformat()))


def paket_bauen(app_dir: Path, ziel_dir: Path, url, token, version=""):
    """Legt den Ordner „Webspace“ und eine Zip-Datei mit allem an, was auf den Webspace gehört."""
    src = Path(app_dir) / "unterwegs"
    host = host_von(url)
    ziel = Path(ziel_dir) / "Webspace"
    ziel.mkdir(parents=True, exist_ok=True)
    dateien = {}
    for rel in WEB_DATEIEN:
        f = src / rel
        if not f.is_file():
            raise FileNotFoundError("Fehlt im Programm: unterwegs/" + rel)
        b = f.read_bytes()
        if rel in ("index.html", "sw.js") and version:
            b = b.replace(b"__VERSION__", version.encode())
        dateien[rel] = b
    dateien[".htaccess"] = htaccess(host).encode()
    dateien["konfig.php"] = konfig_php(host, token).encode()
    for rel, b in dateien.items():
        p = ziel / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
    zp = Path(ziel_dir) / ("Workplace unterwegs %s.zip" % host.split(":")[0])
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, b in dateien.items():
            z.writestr(rel, b)
    return {"ordner": str(ziel), "zip": str(zp), "dateien": sorted(dateien)}


# ---------------------------------------------------------------- Tagesansicht fürs Handy
def _hm(iso):
    return str(iso or "")[11:16]


def _kurz(s, n=120):
    s = re.sub(r"\s+", " ", str(s or "")).strip().replace("[[", "").replace("]]", "")
    s = re.sub(r"\s#[\w-]+", "", s).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _ev(e):
    return {"start": e.get("start"), "end": e.get("end"), "titel": _kurz(e.get("title"), 90), "ort": _kurz(e.get("loc"), 60),
            "kunde": _kurz(e.get("kunde"), 50)}


def _termin(e):
    return {k: e.get(k) for k in ("start", "end", "title", "loc", "project", "persons")}


def _prep_kurz(prep, n=5, laenge=600):
    """Kurzfassung der Terminvorbereitung: die ersten Abschnitte (Ziel, Stand, Gesprächspunkte …), gekürzt."""
    out = []
    for h, t in list(((prep or {}).get("sec") or {}).items())[:n]:
        t = re.sub(r"\[\[([^\]|]+\|)?([^\]]+)\]\]", r"\2", str(t or "")).strip()
        t = re.sub(r"\n{3,}", "\n\n", t)
        if t:
            out.append({"h": _kurz(h, 50), "t": t if len(t) <= laenge else t[:laenge - 1].rstrip() + "…"})
    return out


def _zusagen_zu(name, zusall):
    low = str(name or "").casefold()
    if not low:
        return []
    out = []
    for z in zusall or []:
        if str(z.get("person") or "").casefold() == low and not z.get("done"):
            out.append({"text": _kurz(z.get("text"), 90), "mine": bool(z.get("mine")), "faellig": z.get("due") or ""})
    return out[:4]


def _ev_voll(e, today, tomorrow, zusall, prep_on, detail):
    """Termin für Woche und Detailansicht. Vorbereitung und Personen nur für heute und morgen (detail)."""
    x = _ev(e) | {"key": e.get("key") or (str(e.get("start") or "") + "|" + str(e.get("title") or "")),
                  "projekt": _kurz(e.get("project"), 60), "art": e.get("kind") or "",
                  "personen": [_kurz(p, 40) for p in (e.get("persons") or [])][:6],
                  "vorbereitet": bool(e.get("prep")), "notiert": bool(e.get("followup")),
                  "vorbereitbar": e.get("kind") == "prep" and not e.get("prep") and (e.get("start") or "")[:10] in (today, tomorrow),
                  "termin": _termin(e)}
    if detail:
        x["punkte"] = [_kurz(t, 110) for t in (e.get("todos") or [])][:4]
        x["zuletzt"] = [{"datum": s.get("date"), "text": _kurz(s.get("text"), 160)} for s in (e.get("snips") or [])][:2]
        if prep_on and e.get("prep"):
            x["vorbereitung"] = _prep_kurz(e["prep"])
        leute = {str(p.get("name") or ""): p for p in (e.get("people") or [])}
        x["leute"] = []
        for name in (e.get("persons") or [])[:6]:
            p = leute.get(name) or {}
            last = p.get("last")
            last = last.get("date") if isinstance(last, dict) else last
            x["leute"].append({"name": _kurz(name, 40), "funktion": _kurz(p.get("funktion"), 50), "inst": _kurz(p.get("inst"), 50),
                               "zuletzt": str(last or "")[:10], "zusagen": _zusagen_zu(name, zusall)})
    return x


def _tage(data, now, zusall, prep_on):
    """Heute und die nächsten 7 Tage: Termine (heute und morgen mit Details) und Fristen."""
    today = now.date().isoformat()
    tomorrow = (now.date() + dt.timedelta(days=1)).isoformat()
    ende = (now.date() + dt.timedelta(days=7)).isoformat()
    by, seen = {}, set()
    alle = list(data.get("todays") or []) + [e for L in (data.get("weekev") or {}).values() for e in L] + list(data.get("upcoming") or [])
    for e in alle:          # heute, Arbeitstage der Woche, dazu was „upcoming“ zusätzlich kennt (Wochenende); doppelte nur einmal
        d = str(e.get("start") or "")[:10]
        k = (e.get("start"), e.get("title"))
        if today <= d <= ende and k not in seen:
            seen.add(k)
            by.setdefault(d, []).append(e)
    fr = {}
    for z in zusall or []:
        if z.get("mine") and z.get("due") and today <= z["due"] <= ende and not z.get("done"):
            fr.setdefault(z["due"], []).append({"text": _kurz(z.get("text"), 100), "person": _kurz(z.get("person"), 40)})
    out = []
    for i in range(8):
        d = (now.date() + dt.timedelta(days=i)).isoformat()
        evs = sorted((e for e in by.get(d, []) if e.get("kind") != "pause"), key=lambda e: e.get("start") or "")
        if not evs and not fr.get(d):
            continue
        out.append({"datum": d, "termine": [_ev_voll(e, today, tomorrow, zusall, prep_on, d in (today, tomorrow)) for e in evs][:12],
                    "fristen": fr.get(d, [])[:6]})
    return out


def _kunden(data, now, kunde_status):
    """Alle Kunden, die nicht ruhen. Projekte, Verlauf und Kontaktdaten stehen nur einmal im Paket, das Handy verweist über den Namen darauf."""
    today = now.date()
    out = []
    for k in data.get("kunden") or []:
        st = (kunde_status or {}).get(k.get("name")) or ""
        if st in ("ruht", "ehemalig"):
            continue
        ds = [t.get("date") for t in k.get("talks") or []] + [n.get("date") for n in k.get("notes") or []]
        staff = [p for p in k.get("people") or [] if not p.get("other")]      # Projektbeteiligte anderer Organisationen sind keine Ansprechpersonen des Kunden
        ds.append((k.get("org") or {}).get("letzter"))      # wie auf der Kontaktkarte: auch Kalendertermine und Notizen der Projekte
        for p in staff:
            last = p.get("last")
            ds.append(last.get("date") if isinstance(last, dict) else last)
        for p in k.get("proj") or []:
            ds.append((p.get("last_talk") or {}).get("date"))
        ds = sorted(str(x)[:10] for x in ds if x and re.fullmatch(r"\d{4}-\d\d-\d\d", str(x)[:10]) and str(x)[:10] <= today.isoformat())
        last = ds[-1] if ds else ""
        zus = sorted((z for z in k.get("zus") or [] if not z.get("done")), key=lambda z: (not z.get("mine"), z.get("due") or "9999"))
        out.append({"name": _kurz(k.get("name"), 60), "tage": (today - dt.date.fromisoformat(last)).days if last else None,
                    "aktiv": st != "nebenprojekt" and any(p.get("group") == "active" for p in k.get("proj") or []),
                    "projekte": len(k.get("proj") or []),          # nur für Handy-Apps, die noch nicht auf 2.30.0 sind
                    "zusagen": [{"text": _kurz(z.get("text"), 90), "mine": bool(z.get("mine")), "person": _kurz(z.get("person"), 40),
                                 "faellig": z.get("due") or ""} for z in zus][:6], "zusagen_n": len(zus),
                    "personen": [_kurz(p.get("name"), 60) for p in staff if p.get("status") != "ehemalig"][:12]})
    return out[:200]


def _personen(personen, zusall):
    """Aktive Kontakte von A bis Z: Name, Funktion, Organisationen, Telefon, E-Mail, letzter Kontakt, Projekte, offene Zusagen."""
    out, seen = [], set()
    for p in personen or []:
        name = str(p.get("name") or "").strip()
        orgs = [o.get("name") for o in p.get("orgs") or [] if isinstance(o, dict) and o.get("name")] or ([p["org"]] if p.get("org") else [])
        k = (name.casefold(), str(orgs[0]).casefold() if orgs else "")
        if not name or k in seen:
            continue
        seen.add(k)
        out.append({"name": _kurz(name, 60), "funktion": _kurz(p.get("funktion"), 80), "orgs": [_kurz(o, 60) for o in orgs][:5],
                    "tel": _kurz(p.get("telefon"), 40), "mail": _kurz(p.get("email"), 90), "zuletzt": str(p.get("letzter") or "")[:10],
                    "projekte": [_kurz(x, 60) for x in p.get("projekte") or []][:6], "zusagen": _zusagen_zu(name, zusall)})
    out.sort(key=lambda x: x["name"].casefold())
    return out[:1500]


NEEDS = ("prep", "due", "plan", "zus", "still")      # Hinweise der Projektseite, die am Handy als Grund zählen
PAST_KIND = {"daily": "notiz", "gespraech": "gespraech", "artefakt": "dokument", "datei": "dokument", "erledigt": "erledigt", "meilenstein": "meilenstein"}
TASKS_MAX, PLANNED_MAX, PAST_MAX = 15, 20, 30


def project_card(v, meetings, favorite, now, own=""):
    """Ein Projekt fürs Handy aus der Projektseite (workplace.view): Gründe, Aufgaben, Personen und Verlauf kommen von dort und werden nicht neu gerechnet.
    Aus dem Verlauf gehen nur Titel und Datum mit. meetings: frühere Termine [{datum, name}], own: Bezeichnung statt eines Kunden, etwa „Eigenes Projekt“."""
    today = now.date().isoformat()
    needs = [x for x in v.get("signals") or [] if x["k"] in NEEDS]
    unprepared = {x["arg"] for x in needs if x["k"] == "prep"}
    planned = [{"d": e["start"], "k": "termin", "t": _kurz(e["title"], 90), "key": e["key"]} | ({"warn": 1} if e["key"] in unprepared else {}) for e in v.get("events") or []]
    todos = sorted(v.get("todos") or [], key=lambda t: (tasks.day(t) or "9999", t.get("text") or ""))
    planned += [{"d": tasks.day(t), "k": "aufgabe", "t": _kurz(t["text"], 90)} | ({"warn": 1} if tasks.late(t, today) else {}) for t in todos if tasks.day(t)]
    past, seen = [], set()
    for x in v.get("timeline") or []:
        if x["k"] == "meilenstein" and not x.get("done"):
            planned.append({"d": x["d"], "k": "meilenstein", "t": _kurz(x["t"], 90)})
        elif x["k"] in PAST_KIND and x["d"] <= today:
            title = _kurz(x["t"], 90)
            past.append({"d": x["d"], "k": PAST_KIND[x["k"]], "t": "Eintrag in der Daily Note" if x["k"] == "daily" and title in (_kurz(v["name"], 90), "Daily Note") else title})
            seen.add((x["d"], title.casefold()))
    for m in meetings or []:          # die Gesprächsnotiz steht schon da, wenn sie heißt wie der Termin
        d, title = str(m.get("datum") or "")[:10], _kurz(m.get("name"), 90)
        over = str(m["datum"]).replace(" ", "T")[:16] < now.isoformat()[:16] if len(str(m.get("datum") or "")) > 10 else d < today      # ohne Uhrzeit erst am Tag danach
        if d and over and (d, title.casefold()) not in seen:
            past.append({"d": d, "k": "termin", "t": title})
            seen.add((d, title.casefold()))
    planned.sort(key=lambda x: x["d"])
    ahead = [x for x in planned if x["d"][:10] >= today]
    shown = [x for x in planned if x["d"][:10] < today][-10:] + ahead[:PLANNED_MAX]       # viele alte Fristen verdrängen nicht, was kommt
    past.sort(key=lambda x: x["d"], reverse=True)
    nxt = next(iter(v.get("events") or []), None)
    people = [p for p in v.get("people") or [] if p.get("src") != "vorschlag" and p.get("status") != "ehemalig"]
    return {"id": v["name"], "name": _kurz(v["name"], 60), "kunde": "" if own else _kurz(v.get("kunde"), 60), "eigen": own, "phase": _kurz(v.get("status"), 30),
            "pausiert": v.get("group") == "paused", "favorit": bool(favorite),
            "gruende": [{"k": x["k"], "t": _kurz(x["t"], 80), "s": _kurz(x["s"], 120)} for x in needs],
            "naechster": {"start": nxt["start"], "titel": _kurz(nxt["title"], 80), "key": nxt["key"], "vorbereitet": bool(nxt.get("prep")), "vorbereitbar": nxt["key"] in unprepared,
                          "termin": _termin(dict(nxt, project=v["name"]))} if nxt else None,
            "zuletzt": max((v.get("facts") or {}).get("kontakt") or "", v.get("mtime") or ""),
            "aufgaben": len(todos), "offen": [{"text": _kurz(t["text"], 120), "tag": tasks.day(t) or "", "warn": bool(tasks.late(t, today)),
                                               "ref": {"path": t["path"], "line": t["line"], "raw": t["raw"]}} for t in todos if t.get("raw")][:TASKS_MAX],
            "personen": [{"name": _kurz(p["name"], 60), "org": _kurz(p.get("inst"), 60)} for p in people][:12],
            "geplant": shown, "geplant_n": len(planned), "bisher": past[:PAST_MAX], "bisher_n": len(past)}


def _hinweis(h, today):
    h = h or {}
    if h.get("date") != today or h.get("none") or not h.get("t"):
        return None
    return {"k": h.get("k"), "t": _kurz(h.get("t"), 140), "b": _kurz(h.get("b"), 240), "aufgabe": _kurz(h.get("task"), 120),
            "proj": _kurz(h.get("proj"), 60), "erledigt": h.get("done") or ""}


NEWS_DAYS, EVENT_DAYS, NEWS_MAX, EVENT_MAX = 14, 60, 100, 60      # Horizont fürs Handy: ein Ausschnitt, alles steht am PC


def _http(u):
    return str(u or "") if re.match(r"https?://[^\s]+$", str(u or "")) and len(str(u)) <= 600 else ""


def news_ref(n):
    """Kennung einer Meldung. Das Handy schickt nur sie zurück, die Angaben liest der PC aus seinem eigenen Bestand."""
    return hashlib.sha1(("%s|%s" % (n.get("link") or "", n.get("title") or "")).encode("utf-8")).hexdigest()[:14]


def event_ref(e):
    """Kennung einer Veranstaltung. Bleibt gleich, wenn ein Eintrag aus einem Kalender-Feed durch seinen Status eine Nummer bekommt."""
    return hashlib.sha1(("%s|%s|%s" % (e.get("link") or "", e.get("von") or "", e.get("title") or "")).encode("utf-8")).hexdigest()[:14]


def _suggestions(items, news):
    """Offene Vorschläge mit ihrer Art, damit auf dem Handy steht, was ein Tipp auslöst. Kontaktangaben zuletzt, davon gibt es oft viele."""
    texts = {n["link"]: n.get("summary") for n in news or [] if n.get("link")}
    out = []
    for v in sorted((x for x in items or [] if x.get("status") == "offen"), key=lambda x: x.get("art") == "angabe")[:5]:
        d = v.get("daten") if isinstance(v.get("daten"), dict) else {}
        link = v.get("key") if v.get("art") == "chance" else d.get("url") or d.get("quelle")
        out.append({"id": v["id"], "titel": _kurz(v.get("titel"), 160), "beleg": _kurz(v.get("beleg"), 400), "art": v.get("art") or "", "typ": _kurz(d.get("typ"), 20),
                    "text": _kurz(d.get("text") or d.get("regel"), 240), "worum": _kurz(texts.get(v.get("key")), 300), "quelle": _kurz(v.get("quelle"), 120), "link": _http(link)})
    return out


def _horizon(data, now):
    """Meldungen der letzten zwei Wochen und Veranstaltungen der nächsten zwei Monate. Ausgeblendete Veranstaltungen fehlen wie am PC."""
    names = data.get("newsNames") or {}
    since, today = (now.date() - dt.timedelta(days=NEWS_DAYS)).isoformat(), now.date().isoformat()
    until = (now.date() + dt.timedelta(days=EVENT_DAYS)).isoformat()
    news = sorted((n for n in data.get("newsAll") or [] if n.get("title") and str(n.get("date") or "")[:10] >= since), key=lambda n: str(n["date"]), reverse=True)
    evs = sorted((e for e in data.get("evAll") or [] if e.get("title") and e.get("von") and e.get("status") != "nein"
                  and str(e.get("bis") or e["von"]) >= today and str(e["von"]) <= until), key=lambda e: str(e["von"]))
    return {"tage": NEWS_DAYS, "news_mehr": max(0, len(news) - NEWS_MAX), "events_mehr": max(0, len(evs) - EVENT_MAX),
            "news": [{"id": news_ref(n), "titel": _kurz(n["title"], 200), "datum": str(n["date"])[:10], "quelle": _kurz(n.get("via") or n.get("source"), 60),
                      "text": _kurz(n.get("summary"), 300), "kunden": [_kurz(names.get(k) or k, 50) for k in n.get("kunden") or []][:3],
                      "themen": [_kurz(t, 40) for t in n.get("themen") or []][:3], "link": _http(n.get("link"))} for n in news[:NEWS_MAX]],
            "events": [{"id": event_ref(e), "titel": _kurz(e["title"], 200), "von": str(e["von"])[:10], "bis": str(e.get("bis") or "")[:10], "offen": bool(e.get("open")),
                        "zeit": _kurz(e.get("zeit"), 20), "ort": _kurz(e.get("ort"), 80), "veranstalter": _kurz(e.get("veranstalter"), 80), "status": e.get("status") or "",
                        "format": e.get("format") or "", "text": _kurz(e.get("desc"), 300), "themen": [_kurz(t, 40) for t in e.get("themes") or []][:3],
                        "link": _http(e.get("link"))} for e in evs[:EVENT_MAX]]}


def spiegel(data, vorschlaege, ampel, log, jobs, now, vorname="", hint=None, kunde_status=None, fertig=None, prep_on=True, personen=None, projects=()):
    """Tagesansicht fürs Handy: Tag, Woche, Termin-Details, Projekte (fertig aus project_card), Kunden. Keine Gesprächsnotizen, keine Dokumente,
    im Verlauf nur Titel und Datum; von der Terminvorbereitung nur eine Kurzfassung (abschaltbar)."""
    data = data or {}
    nowiso = now.isoformat(timespec="minutes")
    today = now.date().isoformat()
    tomorrow = (now.date() + dt.timedelta(days=1)).isoformat()
    evs = sorted(data.get("todays") or [], key=lambda e: e.get("start") or "")
    up = sorted(data.get("upcoming") or [], key=lambda e: e.get("start") or "")
    nxt = next((e for e in evs + up if (e.get("end") or e.get("start") or "") >= nowiso and e.get("kind") != "pause"), None)
    naechstes = None
    if nxt:
        naechstes = _ev(nxt) | {
            "personen": [_kurz(p, 40) for p in (nxt.get("persons") or [])][:4],
            "projekt": _kurz(nxt.get("project"), 60),
            "punkte": [_kurz(t, 110) for t in (nxt.get("todos") or [])][:3],
            "zuletzt": [_kurz(s.get("text"), 140) for s in (nxt.get("snips") or [])][:2],
            "vorbereitet": bool(nxt.get("prep")),
            "vorbereitbar": nxt.get("kind") == "prep" and not nxt.get("prep") and (nxt.get("start") or "")[:10] in (today, tomorrow),
            "termin": _termin(nxt),
            "key": nxt.get("key") or (str(nxt.get("start") or "") + "|" + str(nxt.get("title") or "")),
        }
    heute = [_ev(e) for e in evs if (e.get("end") or "") >= nowiso and e is not nxt]
    morgen = [_ev(e) for e in up if (e.get("start") or "")[:10] == tomorrow][:8]
    auf = []
    for t in (data.get("todayT") or [])[:15]:
        if t.get("raw"):
            auf.append({"art": "aufgabe", "text": _kurz(t.get("text"), 120),
                        "projekt": "" if str(t.get("project") or "").startswith("Daily") else _kurz(t.get("project"), 40),
                        "ref": {"path": t["path"], "line": t["line"], "raw": t["raw"]}})
    week_end = (now.date() + dt.timedelta(days=7)).isoformat()
    fr = [z for z in data.get("zusall") or [] if z.get("mine") and z.get("due") and (z.get("sched") or z["due"]) <= week_end and z.get("raw") and z["raw"] not in {a["ref"]["raw"] for a in auf}]
    fr.sort(key=lambda z: z["due"])
    fristen = [{"art": "zusage", "text": _kurz(z.get("text"), 120), "faellig": z["due"], "person": _kurz(z.get("person"), 40),
                "ref": {"path": z["path"], "line": z["line"], "raw": z["raw"]}} for z in fr[:8]]
    vs = _suggestions(vorschlaege, data.get("newsAll"))
    wichtig = [_kurz(a.get("text"), 140) for a in ((ampel or {}).get("red") or [])][:3] + \
              [_kurz(a.get("text"), 140) for a in ((ampel or {}).get("yellow") or [])][:2]
    return {"v": V, "stand": now.isoformat(timespec="seconds"), "vorname": vorname, "naechstes": naechstes, "heute": heute,
            "morgen": morgen, "aufgaben": auf, "fristen": fristen, "vorschlaege": vs, "vorschlaege_mehr": sum(1 for v in vorschlaege or [] if v.get("status") == "offen") - len(vs),
            "wichtig": wichtig, "horizont": _horizon(data, now),
            "laeuft": [_kurz(j, 80) for j in (jobs or [])][:3],
            "fertig": [{"at": x.get("at"), "text": _kurz(x.get("text"), 100)} for x in (fertig or [])][:5],
            "tage": _tage(data, now, data.get("zusall") or [], prep_on), "kunden": _kunden(data, now, kunde_status),
            "projekte": list(projects), "personen": _personen(personen, data.get("zusall") or []), "personen_an": personen is not None, "hinweis": _hinweis(hint, today), "vorbereitung_an": bool(prep_on),
            "log": [{"at": x.get("at"), "text": _kurz(x.get("text"), 120)} for x in (log or [])][:6]}


def spiegel_kern(sp):
    """Inhalt ohne Zeitstempel, um unnötiges Hochladen zu vermeiden."""
    return hashlib.sha256(json.dumps({k: v for k, v in sp.items() if k != "stand"}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# ---------------------------------------------------------------- Eingang vom Handy
ARTEN = ("text", "audio", "erledigt", "vorschlag", "vorbereiten", "hinweis", "news", "event", "favorit")
ZWECKE = ("diktat", "notiz", "auftrag", "merken", "abschluss")     # wofür ein Text oder eine Aufnahme gedacht ist
ZIELE = ("done", "tomorrow", "next")                                 # Aufgabe: erledigt, morgen, nächste Woche
AUDIO_ENDUNG = {"audio/mp4": ".m4a", "audio/aac": ".aac", "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mpeg": ".mp3", "audio/wav": ".wav"}


def eingang_lesen(key, geraet, blob):
    """Entschlüsseln und prüfen. Gibt ein dict mit „typ“ zurück oder wirft ValueError."""
    d = json.loads(entschluesseln(key, "eingang", geraet, blob).decode("utf-8"))
    if not isinstance(d, dict) or d.get("typ") not in ARTEN:
        raise ValueError("Unbekannte Nachricht")
    d["msg_id"] = str(d.get("msg_id") or "")[:40]            # ältere Handy-Fassungen senden keine
    if d["typ"] in ("text", "audio"):
        d["zweck"] = d.get("zweck") if d.get("zweck") in ZWECKE else "diktat"
        t = d.get("termin") if isinstance(d.get("termin"), dict) else {}
        d["termin"] = {k: _kurz(t.get(k), 90) for k in ("titel", "start", "projekt", "kunde")} if t else {}
        if t.get("personen"):
            d["termin"]["personen"] = [_kurz(x, 40) for x in list(t.get("personen") or [])[:8]]
        d["kunde"] = _kurz(d.get("kunde"), 60)
        d["projekt"] = re.sub(r"\s+", " ", str(d.get("projekt") or "")).strip()[:200]      # voller Name, damit work/place das Projekt findet
        d["person"] = _kurz(d.get("person"), 60)
    if d["typ"] == "erledigt":
        d["ziel"] = d.get("ziel") if d.get("ziel") in ZIELE else "done"
    if d["typ"] in ("news", "event"):
        d["ref"], d["titel"] = str(d.get("ref") or "")[:40], _kurz(d.get("titel"), 90)
        d["op"] = d.get("op") if d.get("op") in (("task", "keep") if d["typ"] == "news" else ("task", "status")) else ""
        d["status"] = d.get("status") if d.get("status") in ("", "interessant", "dabei", "nein") else None
        if not d["ref"] or not d["op"] or d["op"] == "status" and d["status"] is None:
            raise ValueError("Unbekannte Nachricht")
    if d["typ"] == "favorit":
        d["projekt"], d["an"] = str(d.get("projekt") or "").strip()[:200], d.get("an") is True
        if not d["projekt"]:
            raise ValueError("Unbekannte Nachricht")
    if d["typ"] == "hinweis":
        d["mode"] = d.get("mode") if d.get("mode") in ("ok", "later", "task") else "ok"
        d["k"] = str(d.get("k") or "")[:200]
    if d["typ"] == "text":
        d["text"] = str(d.get("text") or "").strip()       # nichts kürzen; die Größe begrenzt schon der Webspace (MAX_PAKET)
    if d["typ"] == "audio":
        mime = str(d.get("mime") or "").split(";")[0].strip().lower()
        d["endung"] = AUDIO_ENDUNG.get(mime, ".m4a")
        d["ton"] = b64u_dec(str(d.get("ton") or ""))
        if len(d["ton"]) < 500:
            raise ValueError("Aufnahme zu kurz")
    return d
