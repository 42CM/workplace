"""Social Media für Workplace: Kanäle verbinden, Beiträge per Knopf posten, eigene Zahlen lesen.

Kanäle: LinkedIn (Posten über „Share on LinkedIn“, Lesen über die Datenportabilitäts-Schnittstelle),
Mastodon und Bluesky (offene Schnittstellen). X wird bewusst nicht unterstützt.

Zugangsdaten liegen nur im Datenordner (social-zugang.json), nie im Vault und nie im Programmordner.
Workplace postet nur, wenn du im Dialog ausdrücklich auf „Posten“ drückst.
"""
import datetime as dt
import json
import re
import secrets
import threading
import time
import urllib.parse
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

KANAELE = {
    "linkedin": {"name": "LinkedIn", "limit": 3000, "post": True},
    "mastodon": {"name": "Mastodon", "limit": 500, "post": True},
    "bluesky": {"name": "Bluesky", "limit": 300, "post": True},
}
LI_AUTH = "https://www.linkedin.com/oauth/v2/authorization"
LI_TOKEN = "https://www.linkedin.com/oauth/v2/accessToken"
LI_API = "https://api.linkedin.com"
def _li_version():
    """LinkedIn verlangt eine Monatsfassung (JJJJMM) und hält jede etwa ein Jahr. Zwei Monate zurück ist sicher veröffentlicht und lange gültig."""
    d = dt.date.today().replace(day=1) - dt.timedelta(days=45)
    return d.strftime("%Y%m")


LI_VERSION = _li_version()     # Posts-Schnittstelle; die Datenportabilität verlangt eigens 202312
LI_SCOPE_POST = "openid profile w_member_social"
LI_SCOPE_DMA = "r_dma_portability_self_serve"
BSKY = "https://bsky.social/xrpc/"
UA = "Workplace (Desktop-App)"

_lock = threading.Lock()
_states = {}                   # OAuth-state → (art, Zeit)


class Fehler(Exception):
    pass


# ---------- Ablage ----------
def _datei(data_dir):
    return Path(data_dir) / "social-zugang.json"


def laden(data_dir):
    try:
        return json.loads(_datei(data_dir).read_text(encoding="utf-8"))
    except Exception:
        return {}


def speichern(data_dir, d):
    with _lock:
        p = _datei(data_dir)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)


def _cache(data_dir):
    return Path(data_dir) / "social-zahlen.json"


# ---------- HTTP ----------
def http(method, url, data=None, headers=None, form=False, timeout=25):
    """Kleiner HTTP-Helfer ohne Zusatzpakete. Gibt (Status, Kopfzeilen, JSON oder Text) zurück."""
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    body = None
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            body = json.dumps(data).encode()
            h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, st, hd = r.read(), r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        raw, st, hd = e.read(), e.code, {k.lower(): v for k, v in (e.headers or {}).items()}
    except Exception:
        raise Fehler("Keine Verbindung zu %s. Ist das Internet erreichbar?" % urllib.parse.urlsplit(url).hostname)
    txt = raw.decode("utf-8", "replace")
    try:
        js = json.loads(txt) if txt.strip() else {}
    except ValueError:
        js = txt
    return st, hd, js


def http_raw(method, url, body, ctype, headers=None, timeout=60):
    """Wie http, aber mit fertigem Rumpf (Bilddaten, multipart). Gibt (Status, Kopfzeilen, JSON oder Text) zurück."""
    h = {"User-Agent": UA, "Accept": "application/json", "Content-Type": ctype}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, st, hd = r.read(), r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        raw, st, hd = e.read(), e.code, {k.lower(): v for k, v in (e.headers or {}).items()}
    except Exception:
        raise Fehler("Keine Verbindung zu %s. Ist das Internet erreichbar?" % urllib.parse.urlsplit(url).hostname)
    txt = raw.decode("utf-8", "replace")
    try:
        js = json.loads(txt) if txt.strip() else {}
    except ValueError:
        js = txt
    return st, hd, js


def _msg(js):
    if isinstance(js, dict):
        return str(js.get("message") or js.get("error_description") or js.get("error") or js)[:240]
    return str(js)[:240]


# ---------- Status für die Oberfläche (ohne Geheimnisse) ----------
def status(data_dir):
    d, out = laden(data_dir), []
    today = dt.date.today().isoformat()
    li = d.get("linkedin") or {}
    out.append({"typ": "linkedin", "name": "LinkedIn", "app": bool(li.get("client_id")), "verbunden": bool(li.get("token")),
                "konto": li.get("name", ""), "bis": li.get("bis", ""), "abgelaufen": bool(li.get("bis") and li["bis"] < today),
                "lesen": bool(li.get("dma_token")), "lesen_bis": li.get("dma_bis", ""), "dma_app": bool(li.get("dma_client_id"))})
    ma = d.get("mastodon") or {}
    out.append({"typ": "mastodon", "name": "Mastodon", "verbunden": bool(ma.get("token")), "konto": ma.get("konto", ""), "instanz": ma.get("instanz", "")})
    bs = d.get("bluesky") or {}
    out.append({"typ": "bluesky", "name": "Bluesky", "verbunden": bool(bs.get("passwort")), "konto": bs.get("handle", "")})
    return out


def ablauf(data_dir):
    """LinkedIn-Anmeldung endet in höchstens 14 Tagen (oder ist abgelaufen): Hinweis für die Statusanzeige."""
    li = laden(data_dir).get("linkedin") or {}
    try:
        days = (dt.date.fromisoformat(li.get("bis") or "") - dt.date.today()).days
    except ValueError:
        return None
    return {"typ": "linkedin", "bis": li["bis"], "days": days} if li.get("token") and days <= 14 else None


def verbunden(data_dir):
    return [k["typ"] for k in status(data_dir) if k["verbunden"] and not k.get("abgelaufen")]


# ---------- Einrichten ----------
def _instanz(u):
    u = str(u or "").strip().rstrip("/")
    if not u:
        raise Fehler("Bitte die Adresse deiner Mastodon-Instanz angeben, z. B. https://mastodon.social")
    if not u.startswith("http"):
        u = "https://" + u
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?", u):
        raise Fehler("Die Adresse der Instanz sieht ungültig aus.")
    return u


def einrichten(data_dir, typ, f, http=http):
    """Speichert Zugangsdaten und prüft sie sofort mit einer lesenden Anfrage."""
    d = laden(data_dir)
    if typ == "mastodon":
        inst, tok = _instanz(f.get("instanz")), str(f.get("token") or "").strip()
        if not tok:
            raise Fehler("Bitte den Zugangsschlüssel aus Mastodon einfügen.")
        st, _, js = http("GET", inst + "/api/v1/accounts/verify_credentials", headers={"Authorization": "Bearer " + tok})
        if st != 200:
            raise Fehler("Mastodon lehnt den Schlüssel ab: " + _msg(js))
        d["mastodon"] = {"instanz": inst, "token": tok, "id": js.get("id"), "konto": "@%s@%s" % (js.get("username", ""), inst.split("//")[1])}
    elif typ == "bluesky":
        h, pw = str(f.get("handle") or "").strip().lstrip("@"), str(f.get("passwort") or "").strip()
        if not h or not pw:
            raise Fehler("Bitte Handle und App-Passwort angeben.")
        s = _bsky_session(h, pw, http)
        d["bluesky"] = {"handle": h, "passwort": pw, "did": s["did"]}
    elif typ == "linkedin":
        cid, sec = str(f.get("client_id") or "").strip(), str(f.get("client_secret") or "").strip()
        li = d.get("linkedin") or {}
        if f.get("dma"):
            if not cid or not sec:
                raise Fehler("Bitte Client-ID und Client-Secret der Lese-App angeben.")
            li.update({"dma_client_id": cid, "dma_client_secret": sec})
        else:
            if not cid or not sec:
                raise Fehler("Bitte Client-ID und Client-Secret aus der LinkedIn-App angeben.")
            li.update({"client_id": cid, "client_secret": sec})
        d["linkedin"] = li
    else:
        raise Fehler("Diesen Kanal unterstützt work/place nicht.")
    speichern(data_dir, d)
    return status(data_dir)


def trennen(data_dir, typ, teil=""):
    d = laden(data_dir)
    if typ == "linkedin" and teil == "lesen":
        li = d.get("linkedin") or {}
        for k in ("dma_token", "dma_bis"):
            li.pop(k, None)
    elif typ in d:
        d.pop(typ)
    speichern(data_dir, d)
    return status(data_dir)


# ---------- LinkedIn: Anmeldung im Browser ----------
def li_start(data_dir, redirect, dma=False):
    li = laden(data_dir).get("linkedin") or {}
    cid = li.get("dma_client_id" if dma else "client_id")
    if not cid:
        raise Fehler("Zuerst Client-ID und Client-Secret der LinkedIn-App eintragen.")
    state = secrets.token_urlsafe(18)
    _states[state] = ("dma" if dma else "post", time.time())
    q = {"response_type": "code", "client_id": cid, "redirect_uri": redirect, "state": state, "scope": LI_SCOPE_DMA if dma else LI_SCOPE_POST}
    return LI_AUTH + "?" + urllib.parse.urlencode(q)


def li_callback(data_dir, redirect, code, state, http=http):
    art, t = _states.pop(state, (None, 0))
    if not art or time.time() - t > 900:
        raise Fehler("Die Anmeldung ist abgelaufen oder kam nicht von work/place. Bitte noch einmal auf „Verbinden“ klicken.")
    d = laden(data_dir)
    li = d.get("linkedin") or {}
    dma = art == "dma"
    st, _, js = http("POST", LI_TOKEN, {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect,
                                        "client_id": li.get("dma_client_id" if dma else "client_id"),
                                        "client_secret": li.get("dma_client_secret" if dma else "client_secret")}, form=True)
    if st != 200 or not isinstance(js, dict) or not js.get("access_token"):
        raise Fehler("LinkedIn hat die Anmeldung nicht bestätigt: " + _msg(js))
    bis = (dt.date.today() + dt.timedelta(seconds=int(js.get("expires_in") or 0))).isoformat()
    if dma:
        li.update({"dma_token": js["access_token"], "dma_bis": bis})
    else:
        li.update({"token": js["access_token"], "bis": bis})
        st2, _, me = http("GET", LI_API + "/v2/userinfo", headers={"Authorization": "Bearer " + js["access_token"]})
        if st2 == 200 and isinstance(me, dict):
            li.update({"sub": me.get("sub", ""), "name": me.get("name", "")})
    d["linkedin"] = li
    speichern(data_dir, d)
    return art


# ---------- Posten ----------
def _bsky_session(handle, pw, http=http):
    st, _, js = http("POST", BSKY + "com.atproto.server.createSession", {"identifier": handle, "password": pw})
    if st != 200 or not isinstance(js, dict) or not js.get("accessJwt"):
        raise Fehler("Bluesky lehnt die Anmeldung ab: " + _msg(js))
    return js


def _facets(text):
    """Links in Bluesky-Beiträgen klickbar machen (Byte-Positionen in UTF-8)."""
    out = []
    for m in re.finditer(r"https?://[^\s)\]]+", text):
        a = len(text[:m.start()].encode("utf-8"))
        b = a + len(m.group(0).encode("utf-8"))
        out.append({"index": {"byteStart": a, "byteEnd": b}, "features": [{"$type": "app.bsky.richtext.facet#link", "uri": m.group(0)}]})
    return out


MAX_BILDER = 4                 # Mastodon und Bluesky nehmen höchstens vier Bilder je Beitrag
BSKY_MAX = 950_000             # Bluesky: ein Bild höchstens knapp 1 MB


def bild_art(b):
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return ""


def bild_klein(b, max_bytes, max_kante=2000):
    """Verkleinert ein Bild, bis es unter max_bytes liegt (Pillow). Ohne Pillow bleibt es, wie es ist.
    Gibt (Daten, Art, Breite, Höhe) zurück; Breite und Höhe sind 0, wenn unbekannt."""
    art = bild_art(b)
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(b))
        w, h = im.size
    except Exception:
        return b, art, 0, 0
    if len(b) <= max_bytes and max(w, h) <= max_kante:
        return b, art, w, h
    im = im.convert("RGB")
    kante, q = max_kante, 88
    while True:
        k = im.copy()
        k.thumbnail((kante, kante))
        out = io.BytesIO()
        k.save(out, "JPEG", quality=q, optimize=True)
        d = out.getvalue()
        if len(d) <= max_bytes or kante < 500:
            return d, "image/jpeg", k.size[0], k.size[1]
        if q > 70:
            q -= 8
        else:
            kante = int(kante * 0.8)


def _multipart(felder, datei, dateiname, art):
    grenze = "----workplace" + secrets.token_hex(12)
    teile = []
    for k, v in felder.items():
        teile.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (grenze, k, v)).encode("utf-8"))
    teile.append(('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (grenze, dateiname, art)).encode("utf-8"))
    teile.append(datei + b"\r\n")
    teile.append(("--%s--\r\n" % grenze).encode())
    return b"".join(teile), "multipart/form-data; boundary=" + grenze


def _li_bilder(li, bilder, http, http_raw):
    out = []
    H = {"Authorization": "Bearer " + li["token"], "LinkedIn-Version": LI_VERSION, "X-Restli-Protocol-Version": "2.0.0"}
    for b, alt in bilder:
        d, art, _, _ = bild_klein(b, 8_000_000, 4000)
        st, _, js = http("POST", LI_API + "/rest/images?action=initializeUpload", {"initializeUploadRequest": {"owner": "urn:li:person:" + li["sub"]}}, headers=H)
        v = (js or {}).get("value") if isinstance(js, dict) else None
        if st != 200 or not v or not v.get("uploadUrl") or not v.get("image"):
            raise Fehler(("Die Anmeldung bei LinkedIn ist abgelaufen. Bitte neu verbinden." if st == 401 else "LinkedIn nimmt das Bild nicht an: " + _msg(js)))
        st, _, js = http_raw("PUT", v["uploadUrl"], d, art, headers={"Authorization": "Bearer " + li["token"]})
        if st not in (200, 201):
            raise Fehler("LinkedIn: Bild konnte nicht hochgeladen werden (" + _msg(js) + ")")
        out.append({"id": v["image"], "altText": alt[:4000]})
    return out


def _ma_bilder(ma, bilder, http_raw):
    ids = []
    for n, (b, alt) in enumerate(bilder, 1):
        d, art, _, _ = bild_klein(b, 8_000_000, 3000)
        body, ct = _multipart({"description": alt[:1500]} if alt else {}, d, "bild%d.%s" % (n, "png" if art == "image/png" else "jpg"), art or "image/jpeg")
        st, _, js = http_raw("POST", ma["instanz"] + "/api/v2/media", body, ct, headers={"Authorization": "Bearer " + ma["token"]})
        if st not in (200, 202) or not isinstance(js, dict) or not js.get("id"):
            raise Fehler("Mastodon nimmt das Bild nicht an: " + _msg(js))
        ids.append(str(js["id"]))
    return ids


def _bs_bilder(s, bilder, http_raw):
    out = []
    for b, alt in bilder:
        d, art, w, h = bild_klein(b, BSKY_MAX, 2000)
        if len(d) > BSKY_MAX:
            raise Fehler("Bluesky: Ein Bild ist zu groß (höchstens knapp 1 MB).")
        st, _, js = http_raw("POST", BSKY + "com.atproto.repo.uploadBlob", d, art or "image/jpeg", headers={"Authorization": "Bearer " + s["accessJwt"]})
        if st != 200 or not isinstance(js, dict) or not js.get("blob"):
            raise Fehler("Bluesky nimmt das Bild nicht an: " + _msg(js))
        it = {"alt": alt[:2000], "image": js["blob"]}
        if w and h:
            it["aspectRatio"] = {"width": w, "height": h}
        out.append(it)
    return out


def posten(data_dir, text, kanaele, bilder=None, http=http, http_raw=http_raw):
    """bilder: Liste aus (Bilddaten, Bildbeschreibung), höchstens vier."""
    text = str(text or "").strip()
    if not text:
        raise Fehler("Der Beitrag ist leer.")
    bilder = [(b, str(a or "").strip()) for b, a in (bilder or []) if b]
    if len(bilder) > MAX_BILDER:
        raise Fehler("Höchstens %d Bilder je Beitrag." % MAX_BILDER)
    for b, _ in bilder:
        if not bild_art(b):
            raise Fehler("Bilder bitte als JPEG, PNG oder GIF.")
    d, res = laden(data_dir), []
    for k in kanaele:
        if k not in KANAELE:
            continue
        lim = KANAELE[k]["limit"]
        if len(text) > lim:
            res.append({"typ": k, "ok": False, "fehler": "Zu lang für %s (%d von %d Zeichen)" % (KANAELE[k]["name"], len(text), lim)})
            continue
        try:
            if k == "linkedin":
                li = d.get("linkedin") or {}
                if not li.get("token") or not li.get("sub"):
                    raise Fehler("LinkedIn ist nicht verbunden.")
                body = {"author": "urn:li:person:" + li["sub"], "commentary": text, "visibility": "PUBLIC",
                        "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
                        "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
                if bilder:
                    im = _li_bilder(li, bilder, http, http_raw)
                    body["content"] = {"media": im[0]} if len(im) == 1 else {"multiImage": {"images": im}}
                st, hd, js = http("POST", LI_API + "/rest/posts", body, headers={"Authorization": "Bearer " + li["token"], "LinkedIn-Version": LI_VERSION, "X-Restli-Protocol-Version": "2.0.0"})
                if st != 201:
                    raise Fehler(("Die Anmeldung bei LinkedIn ist abgelaufen. Bitte neu verbinden." if st == 401 else "LinkedIn: " + _msg(js)))
                urn = hd.get("x-restli-id") or hd.get("x-linkedin-id") or ""
                res.append({"typ": k, "ok": True, "url": "https://www.linkedin.com/feed/update/%s/" % urn if urn else ""})
            elif k == "mastodon":
                ma = d.get("mastodon") or {}
                if not ma.get("token"):
                    raise Fehler("Mastodon ist nicht verbunden.")
                fm = [("status", text), ("visibility", "public")] + [("media_ids[]", i) for i in (_ma_bilder(ma, bilder, http_raw) if bilder else [])]
                st, _, js = http("POST", ma["instanz"] + "/api/v1/statuses", fm,
                                 headers={"Authorization": "Bearer " + ma["token"], "Idempotency-Key": secrets.token_hex(8)}, form=True)
                if st != 200:
                    raise Fehler("Mastodon: " + _msg(js))
                res.append({"typ": k, "ok": True, "url": js.get("url", "")})
            elif k == "bluesky":
                bs = d.get("bluesky") or {}
                if not bs.get("passwort"):
                    raise Fehler("Bluesky ist nicht verbunden.")
                s = _bsky_session(bs["handle"], bs["passwort"], http)
                rec = {"$type": "app.bsky.feed.post", "text": text, "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")}
                fc = _facets(text)
                if fc:
                    rec["facets"] = fc
                if bilder:
                    rec["embed"] = {"$type": "app.bsky.embed.images", "images": _bs_bilder(s, bilder, http_raw)}
                st, _, js = http("POST", BSKY + "com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec},
                                 headers={"Authorization": "Bearer " + s["accessJwt"]})
                if st != 200:
                    raise Fehler("Bluesky: " + _msg(js))
                rk = str(js.get("uri", "")).rsplit("/", 1)[-1]
                res.append({"typ": k, "ok": True, "url": "https://bsky.app/profile/%s/post/%s" % (bs["handle"], rk) if rk else ""})
        except Fehler as e:
            res.append({"typ": k, "ok": False, "fehler": str(e)})
    return res


# ---------- Eigene Zahlen lesen ----------
def _iso(s):
    return str(s or "")[:10]


def zahlen(data_dir, http=http, fresh=False, li_dir="", inbox_dir=""):
    """Eigene Beiträge mit Reaktionen, Follower, wer reagiert. Zwischenspeicher 6 Stunden."""
    cp = _cache(data_dir)
    try:
        old = json.loads(cp.read_text(encoding="utf-8"))
    except Exception:
        old = {}
    if not fresh and old.get("at", 0) > time.time() - 6 * 3600:
        return old
    d, out = laden(data_dir), {"at": time.time(), "kanaele": {}, "posts": [], "reaktion": {}, "fehler": {}}
    ma = d.get("mastodon") or {}
    if ma.get("token"):
        try:
            H = {"Authorization": "Bearer " + ma["token"]}
            st, _, me = http("GET", ma["instanz"] + "/api/v1/accounts/verify_credentials", headers=H)
            if st != 200:
                raise Fehler(_msg(me))
            out["kanaele"]["mastodon"] = {"follower": me.get("followers_count", 0), "konto": ma.get("konto", "")}
            st, _, L = http("GET", ma["instanz"] + "/api/v1/accounts/%s/statuses?limit=40&exclude_reblogs=true&exclude_replies=true" % me["id"], headers=H)
            for i, p in enumerate(L if isinstance(L, list) else []):
                txt = re.sub(r"<[^>]+>", " ", p.get("content", ""))
                out["posts"].append({"typ": "mastodon", "datum": _iso(p.get("created_at")), "text": re.sub(r"\s+", " ", txt).strip()[:280], "url": p.get("url", ""),
                                     "likes": p.get("favourites_count", 0), "teilen": p.get("reblogs_count", 0), "antworten": p.get("replies_count", 0)})
                if i < 8 and p.get("favourites_count"):
                    st, _, A = http("GET", ma["instanz"] + "/api/v1/statuses/%s/favourited_by?limit=40" % p["id"], headers=H)
                    for a in A if isinstance(A, list) else []:
                        nm = a.get("display_name") or a.get("acct")
                        out["reaktion"][nm] = out["reaktion"].get(nm, 0) + 1
        except Fehler as e:
            out["fehler"]["mastodon"] = str(e)
    bs = d.get("bluesky") or {}
    if bs.get("passwort"):
        try:
            s = _bsky_session(bs["handle"], bs["passwort"], http)
            H = {"Authorization": "Bearer " + s["accessJwt"]}
            st, _, pr = http("GET", BSKY + "app.bsky.actor.getProfile?actor=" + urllib.parse.quote(s["did"]), headers=H)
            out["kanaele"]["bluesky"] = {"follower": (pr or {}).get("followersCount", 0) if isinstance(pr, dict) else 0, "konto": "@" + bs["handle"]}
            st, _, F = http("GET", BSKY + "app.bsky.feed.getAuthorFeed?filter=posts_no_replies&limit=40&actor=" + urllib.parse.quote(s["did"]), headers=H)
            for i, it in enumerate((F or {}).get("feed", []) if isinstance(F, dict) else []):
                p = it.get("post") or {}
                if (p.get("author") or {}).get("did") != s["did"]:
                    continue
                rk = str(p.get("uri", "")).rsplit("/", 1)[-1]
                out["posts"].append({"typ": "bluesky", "datum": _iso((p.get("record") or {}).get("createdAt")), "text": str((p.get("record") or {}).get("text", ""))[:280],
                                     "url": "https://bsky.app/profile/%s/post/%s" % (bs["handle"], rk), "likes": p.get("likeCount", 0), "teilen": p.get("repostCount", 0) + p.get("quoteCount", 0), "antworten": p.get("replyCount", 0)})
                if i < 8 and p.get("likeCount"):
                    st, _, LK = http("GET", BSKY + "app.bsky.feed.getLikes?limit=50&uri=" + urllib.parse.quote(p["uri"]), headers=H)
                    for l in (LK or {}).get("likes", []) if isinstance(LK, dict) else []:
                        a = l.get("actor") or {}
                        nm = a.get("displayName") or a.get("handle")
                        out["reaktion"][nm] = out["reaktion"].get(nm, 0) + 1
        except Fehler as e:
            out["fehler"]["bluesky"] = str(e)
    for k, f in out["fehler"].items():        # Kanal gerade nicht erreichbar: letzte bekannte Zahlen weiter zeigen
        if k in (old.get("kanaele") or {}):
            out["kanaele"][k] = dict(old["kanaele"][k], alt=True)
            out["posts"] += [p for p in old.get("posts", []) if p.get("typ") == k]
    li = d.get("linkedin") or {}
    if li.get("dma_token"):
        try:
            out["kanaele"]["linkedin"] = dict(out["kanaele"].get("linkedin") or {}, **li_daten(li["dma_token"], http))
        except Fehler as e:
            out["fehler"]["linkedin"] = str(e)
    st_x = li_statistik(li_dir, inbox_dir)
    if st_x:
        out["kanaele"]["linkedin"] = dict(out["kanaele"].get("linkedin") or {}, statistik=st_x)
    out["posts"].sort(key=lambda p: p["datum"], reverse=True)
    out["reaktion"] = dict(sorted(out["reaktion"].items(), key=lambda x: -x[1])[:30])
    try:
        cp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return out


def li_daten(token, http=http):
    """LinkedIn-Datenportabilität: eigene Beiträge und Kontakte zählen (nur lesen)."""
    H = {"Authorization": "Bearer " + token, "LinkedIn-Version": "202312"}
    res = {}
    for dom, key in (("MEMBER_SHARE_INFO", "beitraege"), ("CONNECTIONS", "kontakte")):
        n, rows, start = 0, [], 0
        while start < 2000:
            st, _, js = http("GET", LI_API + "/rest/memberSnapshotData?q=criteria&domain=%s&start=%d&count=10" % (dom, start), headers=H)
            if st == 401:
                raise Fehler("Die Lese-Anmeldung bei LinkedIn ist abgelaufen.")
            if st != 200 or not isinstance(js, dict):
                break
            els = js.get("elements") or []
            got = [r for e in els for r in (e.get("snapshotData") or [])]
            if not got:
                break
            rows += got
            n += len(got)
            start += 10
        res[key] = n
        if key == "beitraege":
            res["letzte"] = [{"datum": _iso(r.get("Date")), "text": str(r.get("ShareCommentary") or "")[:200], "url": r.get("ShareLink", "")} for r in rows[:20]]
    return res


# ---------- LinkedIn-Statistik aus dem Excel-Export ----------
def _xlsx_rows(p):
    """Liest alle Blätter einer xlsx-Datei als Zeilenlisten (ohne Zusatzpakete)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    out = {}
    with zipfile.ZipFile(p) as z:
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                ss.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rel = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        for sh in wb.find("m:sheets", ns):
            tgt = rel.get(sh.get("{%s}id" % ns["r"]), "")
            path = "xl/" + tgt.lstrip("/").replace("xl/", "") if tgt else ""
            if path not in z.namelist():
                continue
            rows = []
            for row in ET.fromstring(z.read(path)).iter("{%s}row" % ns["m"]):
                vals = []
                for cel in row.findall("m:c", ns):
                    v = cel.find("m:v", ns)
                    t = cel.get("t")
                    if t == "s" and v is not None:
                        vals.append(ss[int(v.text)])
                    elif t == "inlineStr":
                        vals.append("".join(x.text or "" for x in cel.iter("{%s}t" % ns["m"])))
                    else:
                        vals.append(v.text if v is not None else "")
                rows.append(vals)
            out[sh.get("name")] = rows
    return out


def _num(v):
    try:
        return float(str(v).replace(".", "").replace(",", ".")) if re.search(r"\d,\d", str(v)) else float(v)
    except (TypeError, ValueError):
        return None


def _datum(v):
    s = str(v or "").strip()
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s) or re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        a, b, y = m.groups()
        mo, da = (a, b) if "/" in s else (b, a)
        return "%s-%02d-%02d" % (y, int(mo), int(da))
    if re.match(r"\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    n = _num(s)
    if n and 30000 < n < 60000:          # Excel-Datumszahl
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(n))).isoformat()
    return ""


def li_statistik(*dirs):
    """Sucht den neuesten LinkedIn-Statistik-Export (xlsx) und liest Impressionen und Interaktionen je Tag.
    Der Aufbau des Exports ist nicht offiziell beschrieben; gelesen wird jedes Blatt mit einer Datumsspalte
    und einer Spalte „Impressions“/„Impressionen“."""
    files = []
    for d in dirs:
        if d and Path(d).is_dir():
            files += [p for p in Path(d).rglob("*.xlsx") if p.stat().st_size < 20e6]
    files = [p for p in files if re.search(r"content|inhalt|analytics|statist|aggregate|linkedin", p.name, re.I)]
    if not files:
        return None
    p = max(files, key=lambda x: x.stat().st_mtime)
    try:
        sheets = _xlsx_rows(p)
    except Exception:
        return None
    tage = {}
    for rows in sheets.values():
        for hi, h in enumerate(rows[:5]):
            hl = [str(x).lower() for x in h]
            di = next((i for i, x in enumerate(hl) if x in ("date", "datum")), None)
            ii = next((i for i, x in enumerate(hl) if "impression" in x), None)
            if di is None or ii is None:
                continue
            ei = next((i for i, x in enumerate(hl) if "engagement" in x or "interaktion" in x), None)
            for r in rows[hi + 1:]:
                if len(r) <= max(di, ii):
                    continue
                da = _datum(r[di])
                if da:
                    tage[da] = {"imp": _num(r[ii]) or 0, "int": (_num(r[ei]) or 0) if ei is not None and len(r) > ei else 0}
            break
    if not tage:
        return None
    L = sorted(tage.items())
    return {"datei": p.name, "stand": L[-1][0], "tage": [[k, v["imp"], v["int"]] for k, v in L[-365:]]}
