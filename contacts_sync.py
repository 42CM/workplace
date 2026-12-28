"""Contacts from the address book of a Nextcloud (from 2.17.0), read over CardDAV.

    start(address) / poll(login)     sign in with the browser, the Nextcloud issues a password only for work/place
    fetch(server, user, password)    all cards, nothing is changed on the server
    revoke(server, user, password)   gives that password back

Only reading: of the address books this module sends PROPFIND and REPORT, never PUT, POST or DELETE. The cards go through the same comparison
as a file (contacts_import.look), so they end as proposals. Only the fields work/place uses are requested. Redirects are not followed, so that
the password never reaches another server. No AI is used here.
"""
import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import contacts_import

AGENT = "work/place"             # the name under which the sign-in appears in the security settings of the Nextcloud
MAX_BYTES = 64 * 1024 * 1024
NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:carddav", "s": "http://calendarserver.org/ns/"}
FIELDS = ("N", "FN", "ORG", "TITLE", "ROLE", "TEL", "EMAIL", "URL", "ADR", "X-ABLABEL", "X-ABSHOWAS", "KIND", "X-ADDRESSBOOKSERVER-KIND")
OWN_BOOKS = re.compile(r"/z-(server|app)-generated--")      # all accounts of the server, recently contacted: made by the Nextcloud itself
BOOKS = b"""<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" xmlns:s="http://calendarserver.org/ns/"><d:prop><d:resourcetype/><s:getctag/></d:prop></d:propfind>"""
CARDS = ("""<?xml version="1.0" encoding="utf-8"?><c:addressbook-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav"><d:prop><c:address-data>%s</c:address-data></d:prop><c:filter/></c:addressbook-query>"""
         % "".join('<c:prop name="%s"/>' % f for f in FIELDS)).encode()


class SyncError(Exception):
    """The text is meant for people. denied: the password is no longer valid."""

    def __init__(self, text, denied=False):
        super().__init__(text)
        self.denied = denied


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _secure(url):
    u = urllib.parse.urlsplit(url)
    return bool(u.hostname) and (u.scheme == "https" or u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"))


def _origin(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme, u.hostname, u.port or (443 if u.scheme == "https" else 80)


def _http(method, url, body=None, headers=None, login=None, timeout=60):
    """(status, body, headers)"""
    if not _secure(url):
        raise SyncError("Die Verbindung zur Nextcloud muss verschlüsselt sein (https).")
    h = {"User-Agent": AGENT, **(headers or {})}
    if login:
        h["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % login).encode("utf-8")).decode()
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
            data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise SyncError("Das Adressbuch ist zu groß, um es zu lesen.")
            return r.status, data, r.headers
    except urllib.error.HTTPError as ex:
        with ex:
            return ex.code, b"", ex.headers
    except (OSError, ValueError, urllib.error.URLError):
        raise SyncError("Die Nextcloud ist nicht erreichbar. work/place versucht es später noch einmal.")
    except Exception as ex:             # http.client: the connection broke off in the middle
        raise SyncError("Die Antwort der Nextcloud ist unvollständig (%s)." % type(ex).__name__)


# ---------------------------------------------------------------- signing in
def address(text):
    """The address of the Nextcloud from what the user entered, also from a copied link to one of its pages."""
    s = str(text or "").strip()
    if not s or re.search(r"\s", s):
        raise SyncError("Bitte die Adresse deiner Nextcloud angeben, zum Beispiel cloud.example.org.")
    u = urllib.parse.urlsplit(s if "://" in s else "https://" + s)
    if "@" in u.netloc or not _secure(u._replace(path="").geturl()):
        raise SyncError("Bitte die Adresse deiner Nextcloud mit https:// angeben, ohne Benutzername.")
    path = re.split(r"/(?:index\.php|apps|remote\.php|login|settings|s|f)(?:/|$)", u.path + "/")[0].rstrip("/")
    return "%s://%s%s" % (u.scheme, u.netloc, path)


def _json(data):
    try:
        d = json.loads(data.decode("utf-8"))
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def start(text):
    """Login flow v2 of the Nextcloud: {"server", "token", "endpoint", "login"}. The user opens login in the browser."""
    server = address(text)
    st, data, _ = _http("POST", server + "/index.php/login/v2", b"", timeout=20)
    d = _json(data)
    p = d.get("poll") if isinstance(d.get("poll"), dict) else {}
    login, endpoint, token = str(d.get("login") or ""), str(p.get("endpoint") or ""), str(p.get("token") or "")
    if st != 200 or not (login and endpoint and token):
        raise SyncError("Unter dieser Adresse antwortet keine Nextcloud. Nimm die Adresse, mit der du sie im Browser öffnest.")
    if not (_secure(login) and _secure(endpoint) and _origin(login) == _origin(endpoint) == _origin(server)):
        raise SyncError("Die Nextcloud nennt für die Anmeldung eine andere Adresse. Nimm die Adresse, die nach dem Anmelden im Browser steht.")
    return {"server": server, "token": token, "endpoint": endpoint, "login": login}


def poll(flow):
    """None while the user has not confirmed yet, then (server, user, password). The Nextcloud hands them out once."""
    st, data, _ = _http("POST", flow["endpoint"], urllib.parse.urlencode({"token": flow["token"]}).encode(), {"Content-Type": "application/x-www-form-urlencoded"}, timeout=20)
    if st == 404:
        return None
    d = _json(data)
    if st != 200 or not d.get("loginName") or not d.get("appPassword"):
        raise SyncError("Die Anmeldung bei der Nextcloud hat nicht geklappt (Antwort %d)." % st)
    return flow["server"], str(d["loginName"]), str(d["appPassword"])


def revoke(server, user, password):
    """True when the Nextcloud has deleted the password of work/place."""
    try:
        return _http("DELETE", server + "/ocs/v2.php/core/apppassword", None, {"OCS-APIRequest": "true"}, (user, password), 20)[0] == 200
    except SyncError:
        return False


# ---------------------------------------------------------------- reading
def _dav(method, url, body, login, depth, timeout=60):
    st, data, _ = _http(method, url, body, {"Content-Type": "application/xml; charset=utf-8", "Depth": depth}, login, timeout)
    if st in (401, 403):
        raise SyncError("Die Nextcloud lässt work/place nicht mehr lesen. Bitte neu verbinden.", True)
    if st in (429, 503):
        raise SyncError("Die Nextcloud ist gerade nicht bereit (Antwort %d). work/place versucht es später noch einmal." % st)
    if st != 207:
        raise SyncError("Die Nextcloud antwortet nicht wie erwartet (Antwort %d)." % st)
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise SyncError("Die Antwort der Nextcloud ist unvollständig.")


def _find(server, url, prop, ns, login):
    """An address the server names as a property, always on the same server."""
    body = '<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" xmlns:c="%s"><d:prop><%s/></d:prop></d:propfind>' % (NS["c"], ns + ":" + prop)
    e = _dav("PROPFIND", url, body.encode(), login, "0").find(".//%s:%s/d:href" % (ns, prop), NS)
    if e is None or not (e.text or "").strip():
        raise SyncError("In dieser Nextcloud ist kein Adressbuch zu finden. Ist die App „Kontakte“ dort eingeschaltet?")
    return _same(server, url, e.text.strip())


def _same(server, base, href):
    url = urllib.parse.urljoin(base, href)
    if _origin(url) != _origin(server):
        raise SyncError("Die Nextcloud verweist auf einen anderen Server. work/place liest dort nicht.")
    return url


def books(server, user, password):
    """{address of the book: its state}. The state changes with every change of a card."""
    login = (user, password)
    me = _find(server, server + "/remote.php/dav/", "current-user-principal", "d", login)
    home = _find(server, me, "addressbook-home-set", "c", login)
    out = {}
    for r in _dav("PROPFIND", home, BOOKS, login, "1").findall("d:response", NS):
        href = (r.findtext("d:href", "", NS) or "").strip()
        if href and r.find(".//d:resourcetype/c:addressbook", NS) is not None and not OWN_BOOKS.search(href):
            out[_same(server, home, href)] = r.findtext(".//s:getctag", "", NS) or ""
    return out


def fetch(server, user, password, known=None):
    """(state, cards). cards is None when nothing changed since the state known."""
    now = books(server, user, password)
    if known is not None and known == now and all(now.values()):
        return now, None
    texts = []
    for url in now:
        tree = _dav("REPORT", url, CARDS, (user, password), "1", 180)
        texts += [e.text for e in tree.iterfind(".//c:address-data", NS) if e.text]
    try:
        return now, contacts_import.parse("\n".join(texts).encode("utf-8")) if texts else []
    except contacts_import.Unreadable as ex:
        if "keine Kontakte" in str(ex) or "keine Spalten" in str(ex):
            return now, []
        raise SyncError(str(ex))
