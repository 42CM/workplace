"""Address book of a Nextcloud (contacts_sync.py, secret_store.py) against a stand-in for the server: signing in, reading, errors, ending.
The most important cases: nothing is written to the server, nothing reaches the database without the user, the password is in no file.

    python werkzeuge/tests/contactssynctest.py            all cases
    python werkzeuge/tests/contactssynctest.py reads      one case
"""
import json
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
DATA = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["BRIEFING_DATA"] = str(Path(DATA.name) / "data")
(Path(DATA.name) / "data").mkdir()
VAULT = Path(DATA.name) / "vault"
for folder in ("System", "Organisationen", "Personen"):
    (VAULT / folder).mkdir(parents=True)
CONFIG = Path(DATA.name) / "data" / "config.json"
CONFIG.write_text(json.dumps({"vault_path": str(VAULT), "app": {"user_name": "Alex Beispiel"}}), encoding="utf-8")
sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
import cloud_stand_in as F  # noqa: E402
import contacts_sync as S  # noqa: E402
import kern as K  # noqa: E402
import secret_store  # noqa: E402
import server  # noqa: E402

T = "0511" + " 0000"          # invented numbers
CASES = []


def case(f):
    CASES.append(f)
    return f


def same(name, got, want):
    if got != want:
        raise AssertionError("%s: %r statt %r" % (name, got, want))


def card(name, *lines):
    first, _, last = name.partition(" ")
    return "\r\n".join(["BEGIN:VCARD", "VERSION:3.0", "UID:" + name.replace(" ", "-"), "N:%s;%s;;;" % (last, first), "FN:" + name, *lines, "END:VCARD"])


KIM = card("Kim Neumann", "ORG:Stadt Musterstadt;", "TITLE:Einkauf & Vergabe", "TEL;TYPE=WORK:%s 1" % T, "NOTE:Sehr privat", "BDAY:1980-01-01")


def fails(fn, *words):
    try:
        fn()
    except S.SyncError as ex:
        same("Meldung", all(w in str(ex) for w in words) or str(ex), True)
        return ex
    raise AssertionError("Kein Fehler, erwartet: %s" % (words,))


def signed_in(cloud):
    flow = S.start(cloud.url + "/index.php/apps/contacts/")
    cloud.confirmed = True
    return S.poll(flow)


@case
def addresses(cloud):
    for text, want in (("cloud.example.org", "https://cloud.example.org"), (" https://cloud.example.org/ ", "https://cloud.example.org"), ("https://example.org/nextcloud/index.php/apps/files/?dir=/", "https://example.org/nextcloud"),
                       ("https://cloud.example.org:8443/login", "https://cloud.example.org:8443"), ("cloud.example.org/remote.php/dav/principals/users/alex/", "https://cloud.example.org"), ("https://example.org/apps", "https://example.org")):
        same(text, S.address(text), want)
    for text in ("", "zwei Worte", "http://cloud.example.org", "https://alex:geheim" + "@cloud.example.org", "ftp://example.org", "file:///etc/passwd"):
        fails(lambda: S.address(text), "Adresse")


@case
def sign_in(cloud):
    flow = S.start(cloud.url)
    same("noch nicht bestätigt", S.poll(flow), None)
    cloud.confirmed = True
    same("bestätigt", S.poll(flow), (cloud.url, F.USER, "app-1"))
    same("nur einmal", S.poll(flow), None)
    cloud.redirect = "https://example.org/"
    fails(lambda: S.start(cloud.url), "keine Nextcloud")


@case
def reads(cloud):
    cloud.book([KIM, "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Muster GmbH\r\nORG:Muster GmbH;\r\nX-ABShowAs:COMPANY\r\nEND:VCARD"])
    login = signed_in(cloud)
    state, cards = S.fetch(*login)
    same("Karten", [(x["name"], x["organisation"], x["funktion"], x["company"]) for x in cards], [("Kim Neumann", "Stadt Musterstadt", "Einkauf & Vergabe", False), ("Muster GmbH", "", "", True)])
    n = len(cloud.log)
    same("unverändert", S.fetch(*login, state), (state, None))
    same("dann ohne Abruf der Karten", "REPORT" in [x[0] for x in cloud.log[n:]], False)
    cloud.book([])
    same("leeres Adressbuch", S.fetch(*login, state)[1], [])
    same("nur lesende Anfragen", {x[0] for x in cloud.log if "/dav/" in x[1]}, {"PROPFIND", "REPORT"})
    same("nur das eigene Adressbuch", {x[1] for x in cloud.log if x[0] == "REPORT"}, {F.HOME + "contacts/"})
    same("Privates nicht verlangt", [w for w in ("NOTE", "BDAY", "PHOTO") if any('name="%s"' % w in x[4] for x in cloud.log)], [])


@case
def errors(cloud):
    login = signed_in(cloud)
    cloud.home = "https://example.org/remote.php/dav/addressbooks/users/alex/"
    fails(lambda: S.fetch(*login), "anderen Server")
    cloud.home, other = F.HOME, F.Cloud()
    threading.Thread(target=other.serve_forever, daemon=True).start()
    cloud.redirect = other.url + "/remote.php/dav/"
    fails(lambda: S.fetch(*login), "302")
    same("Passwort geht an keinen anderen Server", other.log, [])
    other.shutdown()
    cloud.redirect = ""
    for status in (500, 503, 429):
        cloud.broken = status
        same("vorübergehend", fails(lambda: S.fetch(*login), str(status)).denied, False)
    cloud.broken, cloud.password = 0, ""
    same("Zugriff beendet", fails(lambda: S.fetch(*login), "neu verbinden").denied, True)
    cloud.shutdown()
    cloud.server_close()
    same("nicht erreichbar", fails(lambda: S.fetch(*login), "nicht erreichbar").denied, False)
    same("abmelden ohne Netz", S.revoke(*login), False)


@case
def key_store(cloud):
    """On Windows and macOS this is the real key store of the system."""
    name, user, word = "Test", "alex " + str(os.getpid()), "ä" + "x" * 80
    same("leer", secret_store.get(name, user), "")
    try:
        secret_store.put(name, user, word)
        same("gelesen", secret_store.get(name, user), word)
    finally:
        secret_store.remove(name, user)
    same("gelöscht", secret_store.get(name, user), "")
    secret_store.remove(name, user)


def wait(what, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return
        time.sleep(0.1)
    raise AssertionError("Zeit abgelaufen: %s" % {k: v for k, v in server._cs.items() if k != "cards"})


def files():
    """Everything the app wrote, vault and data folder."""
    return b"\n".join(p.read_bytes() for p in Path(DATA.name).rglob("*") if p.is_file())


@case
def whole_way(cloud):
    """Through the server of the app: connect, propose, confirm, change, turn down, end."""
    opened, do = [], lambda op, **kw: server.contacts_connection(server.load_cfg(), dict(kw, op=op))
    server.open_url = opened.append
    with K.Kern(VAULT, create=True) as k:
        k.save("organisation", {"name": "Stadt Musterstadt"})
    rows = lambda: K.Kern(VAULT).rows("person")
    cloud.book([KIM, card("Mira Privat", "TEL;TYPE=HOME:%s 3" % T)])
    same("aus", (do("status")["on"], server.contacts_notice(server.load_cfg())), (False, None))
    same("wartet", (bool(do("connect", address=cloud.url)["login"]), opened), (True, [cloud.url + "/index.php/login/v2/flow/x"]))
    do("cancel")
    same("abgebrochen", do("status")["login"], "")
    do("connect", address=cloud.url)
    cloud.confirmed = True
    wait(lambda: do("status")["at"])
    d = do("status")
    same("verbunden", (d["server"], d["user"], d["n"], d["private"], d["error"]), (cloud.url, F.USER, 1, 1, ""))
    same("gespeichert ist nur der Zugang", json.loads(CONFIG.read_text(encoding="utf-8"))["app"]["contacts_sync"], {"url": cloud.url, "user": F.USER})
    same("nichts in der Datenbank", len(rows()), 0)
    same("Hinweis", server.contacts_notice(server.load_cfg()), {"n": 1, "denied": False})
    got = do("open")
    kim = next(i for i in got["items"] if i["name"] == "Kim Neumann")
    server.contacts_apply(server.load_cfg(), {"token": got["token"], "take": {kim["key"]: {"organisation": "Stadt Musterstadt", "fields": {"telefon": T + " 1", "funktion": kim["funktion"]}}}})
    same("übernommen", ([p["name"] for p in rows()], do("status")["n"]), (["Kim Neumann"], 0))
    cloud.book([KIM.replace(T + " 1", T + " 2").replace("TITLE:Einkauf & Vergabe\r\n", ""), card("Mira Privat", "TEL;TYPE=HOME:%s 3" % T)])
    d = do("now")
    same("Änderung ist nur ein Vorschlag", (d["n"], rows()[0]["telefon"]), (1, T + " 1"))
    got = do("open")
    kim = next(i for i in got["items"] if i["name"] == "Kim Neumann")
    server.contacts_apply(server.load_cfg(), {"token": got["token"], "take": {}, "no": [x["key"] for x in kim["diff"]]})
    same("Nein bleibt Nein", (do("now")["n"], rows()[0]["telefon"]), (0, T + " 1"))
    cloud.book([])
    same("im Adressbuch gelöscht, hier noch da", (do("now")["n"], len(rows())), (0, 1))
    try:
        server.settings_save({"app": {"contacts_sync": {"url": "https://example.org", "user": "x"}}})
    except server.c.Conflict:
        pass
    same("nicht über die Einstellungen änderbar", server._cs_account(server.load_cfg()), (cloud.url, F.USER))
    word = cloud.password
    same("Passwort in keiner Datei", (word.encode() in files(), word in json.dumps(server.zustand_kopie())), (False, False))
    cloud.password = ""
    n = (do("now"), len(cloud.log))[1]
    same("Zugriff beendet", (do("status")["denied"], server.contacts_notice(server.load_cfg())["denied"]), (True, True))
    server._cs["tried"] = 0
    server.tick_contacts(server.load_cfg())
    time.sleep(0.5)
    same("danach keine weiteren Anfragen", len(cloud.log), n)
    do("connect", address=cloud.url)
    cloud.confirmed = True
    key = ("Nextcloud", "%s %s" % (cloud.url, F.USER))
    wait(lambda: cloud.password and secret_store.get(*key) == cloud.password and do("status")["at"])      # erst mit dem neuen Passwort ist die alte Verbindung sicher beendet
    same("getrennt", (do("disconnect")["revoked"], cloud.password, do("status")["on"], server._cs["cards"], len(rows())), (True, "", False, None, 1))
    same("Schlüsselspeicher leer", secret_store.get(*key), "")


def main():
    bad = 0
    for f in [f for f in CASES if not sys.argv[1:] or f.__name__ in sys.argv[1:]]:
        cloud = F.Cloud()
        threading.Thread(target=cloud.serve_forever, daemon=True).start()
        try:
            f(cloud)
            print("ok     %s" % f.__name__)
        except Exception:
            bad += 1
            print("FEHLER %s\n%s" % (f.__name__, traceback.format_exc()))
        finally:
            cloud.shutdown()
            cloud.server_close()
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
