"""Contacts from an address book (contacts_import.py) without a user interface: vCard 2.1 to 4.0, CSV of Outlook and Google, comparison with the
database, confirmed entries only, a second run without duplicates, taking an import back.

    python werkzeuge/tests/contactstest.py            all cases
    python werkzeuge/tests/contactstest.py again      one case
"""
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import contacts_import as I  # noqa: E402
import kern as K  # noqa: E402

T = "0511" + " 0000"          # invented numbers
LONG = "+" + "49-511-00005"
IPHONE = """BEGIN:VCARD
VERSION:3.0
PRODID:-//Apple Inc.//iPhone OS 26.0//EN
N:Musterfrau;Erika;;Dr.;
FN:Dr. Erika Musterfrau
ORG:Stadt Musterstadt;Amt für Digitales
TITLE:Leitung Digitalisierung\\, Daten
EMAIL;type=INTERNET;type=HOME;type=pref:privat@example.org
item1.EMAIL;type=INTERNET:erika@example.org
item1.X-ABLabel:_$!<Work>!$_
TEL;type=HOME;type=VOICE:%(t)s 9
TEL;type=CELL;type=VOICE;type=pref:%(t)s 1
TEL;type=WORK;type=FAX:%(t)s 8
item2.ADR;type=HOME:;;Privatweg 1;Musterstadt;;00000;Deutschland
NOTE:Sehr privat
BDAY:1980-01-01
PHOTO;ENCODING=b;TYPE=JPEG:AAAA
 BBBB:CCCC
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:;Mama;;;
FN:Mama
TEL;type=CELL:%(t)s 2
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:Nachbar;Uwe;;;
FN:Uwe Nachbar
TEL;type=HOME:%(t)s 3
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:;;;;
FN:Muster GmbH
ORG:Muster GmbH;
X-ABShowAs:COMPANY
TEL;type=MAIN:%(t)s 0
item1.ADR;type=WORK:;;Hauptstr. 5;Musterstadt;;00000;Deutschland
item2.URL;type=pref:https://www.example.org
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:Beispiel;Alex;;;
FN:Alex Beispiel
END:VCARD
BEGIN:VCARD
VERSION:3.0
N:Neumann;Kim;;;
FN:Kim Neumann
ORG:Musterstadt GmbH;
EMAIL:kim@example.org
END:VCARD
""".replace("\n", "\r\n") % {"t": T}
OUTLOOK = ('"Anrede","Vorname","Weitere Vornamen","Nachname","Firma","Abteilung","Position","Straße geschäftlich","Ort geschäftlich","Postleitzahl geschäftlich","Fax geschäftlich","Telefon geschäftlich","Telefon privat","Mobiltelefon","E-Mail-Adresse","E-Mail-Typ","E-Mail: Angezeigter Name","Notizen"\r\n'
           '"Frau","Jörg","","Müller","Stadt Musterstadt","IT","Referent","Privat, 1","Ort","0","%s 7","%s 5","%s 6","","joerg@example.org","SMTP","Jörg","Zeile 1\r\nZeile 2"\r\n' % (T, T, T))
GOOGLE = ("First Name,Middle Name,Last Name,Organization Name,Organization Title,E-mail 1 - Label,E-mail 1 - Value,Phone 1 - Label,Phone 1 - Value,Phone 2 - Label,Phone 2 - Value\n"
          "Lea,,Probe,Muster GmbH,Vertrieb,* Work,lea@example.org,Home,%s 4,Work,%s 44\n" % (T, T))
CASES = []


def case(f):
    CASES.append(f)
    return f


def same(what, got, want):
    if got != want:
        raise AssertionError("%s: %r statt %r" % (what, got, want))


def fill(k):
    k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
    k.save("person", {"name": "Erika Musterfrau", "organisation": "Stadt Musterstadt", "telefon": T + " 77"})


def look(k, text=IPHONE):
    return I.look(k, I.parse(text if isinstance(text, bytes) else text.encode("utf-8")), ["Alex Beispiel"])


def by(d):
    return {i["name"]: i for i in d["items"]}


def names(k, typ):
    return sorted(r["name"] for r in k.rows(typ))


@case
def files(k):
    """Every format, umlauts in every encoding, private details stay outside."""
    c = {x["name"]: x for x in I.parse(IPHONE.encode())}
    e = c["Dr. Erika Musterfrau"]
    same("iPhone", (e["organisation"], e["funktion"], [x["value"] for x in e["emails"]], [x["value"] for x in e["phones"]]),
         ("Stadt Musterstadt", "Leitung Digitalisierung, Daten", ["erika@example.org", "privat@example.org"], [T + " 1", T + " 9"]))
    same("Privates gelesen", [x for x in ("Privatweg", "Sehr privat", "1980", "AAAA") if x in repr(list(c.values()))], [])
    m = c["Muster GmbH"]
    same("Firma", (m["company"], m["website"], m["adresse"], m["phones"][0]["kind"]), (True, "https://www.example.org", "Hauptstr. 5, 00000 Musterstadt", "work"))
    for enc in ("utf-8", "utf-8-sig", "cp1252", "utf-16"):
        j = I.parse(OUTLOOK.encode(enc))
        same("Outlook " + enc, [(x["name"], x["organisation"], x["funktion"], x["emails"][0]["value"], [p["value"] for p in x["phones"]]) for x in j], [("Jörg Müller", "Stadt Musterstadt", "Referent", "joerg@example.org", [T + " 5", T + " 6"])])
    g = I.parse(GOOGLE.encode())[0]
    same("Google", (g["name"], g["organisation"], g["funktion"], [(p["value"], p["kind"]) for p in g["phones"]]), ("Lea Probe", "Muster GmbH", "Vertrieb", [(T + " 44", "work"), (T + " 4", "home")]))
    old = "BEGIN:VCARD\r\nVERSION:2.1\r\nN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:M=C3=BCller;J=C3=\r\n=B6rg;;;\r\nTEL;WORK;VOICE:%s 5\r\nEND:VCARD\r\n" % T
    same("vCard 2.1", [(x["name"], x["phones"][0]["kind"]) for x in I.parse(old.encode())], [("Jörg Müller", "work")])
    new = 'BEGIN:VCARD\nVERSION:4.0\nKIND:individual\nFN:Zoë Bei\n spiel\nTEL;VALUE=uri;TYPE="voice,cell":tel:%s;ext=1\nEND:VCARD\nBEGIN:VCARD\nVERSION:4.0\nKIND:group\nFN:Verteiler\nEND:VCARD\n' % LONG
    same("vCard 4.0", [(x["name"], x["phones"][0]) for x in I.parse(new.encode())], [("Zoë Beispiel", {"value": LONG, "kind": "mobile"})])
    for bad in (b"PK\x03\x04xxxx", b"", b"a;b\n1;2\n", b"Hallo", b"BEGIN:VCARD\nEND:VCARD\n", b"\x00\x01\x02\xff" * 50):
        try:
            I.parse(bad)
        except I.Unreadable:
            continue
        raise AssertionError("angenommen: %r" % bad[:20])


@case
def numbers(k):
    same("dieselbe Nummer", len({I.digits(x) for x in (a + "511 / 1234-5" for a in ("0", "+" + "49 ", "+" + "49 (0)", "00" + "49"))}), 1)


@case
def groups(k):
    """Reading changes nothing, only what is certain is chosen in advance."""
    fill(k)
    before = k.db.execute("SELECT count(*) FROM protokoll").fetchone()[0]
    d = look(k)
    it = by(d)
    same("Gruppen", {n: i["group"] for n, i in it.items()}, {"Dr. Erika Musterfrau": "change", "Mama": "name", "Uwe Nachbar": "private", "Muster GmbH": "company", "Kim Neumann": "new_org"})
    e = {x["field"]: x for x in it["Dr. Erika Musterfrau"]["diff"]}
    same("Felder", sorted(e), ["email", "funktion", "telefon"])
    same("Telefon", (e["telefon"]["old"], e["telefon"]["options"]), (T + " 77", [T + " 1", T + " 9"]))
    same("ähnliche Organisation", it["Kim Neumann"]["org_like"], ["Stadt Musterstadt"])
    same("geschrieben", k.db.execute("SELECT count(*) FROM protokoll").fetchone()[0], before)
    same("Outlook", by(look(k, OUTLOOK))["Jörg Müller"]["group"], "new")


def take_some(k):
    it = by(look(k))
    e, m, n = it["Dr. Erika Musterfrau"], it["Muster GmbH"], it["Kim Neumann"]
    return I.apply(k, I.parse(IPHONE.encode()), {
        e["key"]: {"fields": {"email": "erika@example.org"}, "old": {"email": ""}},
        m["key"]: {"fields": {"telefon": T + " 0", "website": "https://www.example.org", "adresse": "Hauptstr. 5, 00000 Musterstadt"}},
        n["key"]: {"organisation": "Neu AG", "fields": {"email": "kim@example.org"}},
        it["Mama"]["key"]: {}}, [it["Uwe Nachbar"]["key"]], ["Alex Beispiel"])


@case
def take(k):
    """Only what was confirmed is in the database."""
    fill(k)
    r = take_some(k)
    same("Ergebnis", (sorted(r["new"]), r["more"], r["orgs"], [x["name"] for x in r["left"]]), (["Kim Neumann", "Muster GmbH"], ["Erika Musterfrau"], ["Neu AG"], ["Mama"]))
    p = k.view("person", k.find("Erika Musterfrau", "person")[1])
    same("nur die bestätigte Angabe", (p["email"], p["telefon"], p["funktion"], p["organisation"]), ("erika@example.org", T + " 77", "", "Stadt Musterstadt"))
    same("Personen", names(k, "person"), ["Erika Musterfrau", "Kim Neumann"])
    same("neue Organisation", k.view("person", k.find("Kim Neumann", "person")[1])["organisation"], "Neu AG")
    same("Name in der Ablehnung", [x[0] for x in k.db.execute("SELECT text || payload FROM suggestion") if "Nachbar" in x[0]], [])


@case
def again(k):
    """A second run creates nothing twice, what was turned down stays turned down."""
    fill(k)
    take_some(k)
    d = look(k)
    it = by(d)
    same("bekannt", (d["same"], "Muster GmbH" in it), (1, False))
    same("abgelehnt", (it["Uwe Nachbar"]["no"], it["Mama"]["no"]), (True, False))
    same("übrige Angaben", sorted(x["field"] for x in it["Dr. Erika Musterfrau"]["diff"]), ["funktion", "telefon"])
    x = next(x for x in it["Dr. Erika Musterfrau"]["diff"] if x["field"] == "telefon")
    I.apply(k, I.parse(IPHONE.encode()), {}, [x["key"]])
    same("abgelehnte Angabe", {x["field"]: x["no"] for x in by(look(k))["Dr. Erika Musterfrau"]["diff"]}, {"telefon": True, "funktion": False})
    I.apply(k, I.parse(IPHONE.encode()), {it["Uwe Nachbar"]["key"]: {}})
    same("doch gewollt", "Uwe Nachbar" in names(k, "person"), True)


@case
def spelling(k):
    """A similar organisation that was chosen knows the spelling of the address book from then on."""
    fill(k)
    n = by(look(k))["Kim Neumann"]
    I.apply(k, I.parse(IPHONE.encode()), {n["key"]: {"organisation": "Stadt Musterstadt", "fields": {"email": "kim@example.org"}}})
    same("Organisationen", names(k, "organisation"), ["Stadt Musterstadt"])
    same("Schreibweise", (k.find("Musterstadt GmbH", "organisation")[1]["name"], "Kim Neumann" in by(look(k))), ("Stadt Musterstadt", False))


@case
def namesakes(k):
    """The same name at another organisation, a shared address and a typing error are questions, never decided alone."""
    fill(k)
    k.save("person", {"name": "Jörg Müller", "organisation": "Stadt Musterstadt", "email": "zentrale@example.org"})
    card = lambda n, g, o, m="": "BEGIN:VCARD\nVERSION:3.0\nN:%s;%s;;;\nORG:%s\n%sEND:VCARD\n" % (n, g, o, "EMAIL:%s\n" % m if m else "")
    text = card("Müller", "Jörg", "Andere AG") + card("Musterfrauu", "Erika", "") + card("Fremd", "Ina", "Dritte AG", "zentrale@example.org") + card("Klein", "Jo", "A AG") + card("Klein", "Jo", "B AG") + card("Klein", "Jo", "B AG", "jo@example.org")
    d = look(k, text)
    same("Rückfragen", sorted((i["name"], i["group"]) for i in d["items"]), [("Erika Musterfrauu", "ask"), ("Ina Fremd", "new_org"), ("Jo Klein", "name"), ("Jo Klein", "new_org"), ("Jörg Müller", "ask")])
    it = by(d)
    j = it["Jörg Müller"]
    r = I.apply(k, I.parse(text.encode()), {j["key"]: {"fields": {}}, it["Erika Musterfrauu"]["key"]: {"same": "yes"}})
    same("offene Rückfrage bleibt liegen", ([x["name"] for x in r["left"]], r["new"]), (["Jörg Müller"], []))
    same("andere Schreibweise", k.find("Erika Musterfrauu", "person")[1]["name"], "Erika Musterfrau")
    r = I.apply(k, I.parse(text.encode()), {j["key"]: {"same": "no", "organisation": "Andere AG", "fields": {}}})
    same("zweite Person", (r["new"], r["left"]), (["Jörg Müller (Andere AG)"], []))


@case
def moved(k):
    """A new employer is a proposal. Taken over, the old one stays with its period."""
    fill(k)
    text = "BEGIN:VCARD\nVERSION:3.0\nN:Musterfrau;Erika;;;\nORG:Neue AG\nTEL;type=WORK:%s 77\nEND:VCARD\n" % T
    k.db.execute("UPDATE person SET erstellt = '2026-01-01T00:00:00'")
    k.db.execute("UPDATE zugehoerig SET starts_on = '2026-01-01'")
    e = by(look(k, text))["Erika Musterfrau"]
    same("Wechsel", (e["group"], [(x["field"], x["old"], x["options"]) for x in e["diff"]]), ("change", [("organisation", "Stadt Musterstadt", ["Neue AG"])]))
    r = I.apply(k, I.parse(text.encode()), {e["key"]: {"fields": {"organisation": "Neue AG"}, "old": {"organisation": "Stadt Musterstadt"}}})
    p = k.find("Erika Musterfrau", "person")[1]
    same("übernommen", (r["more"], k.name_of("organisation", p["organisation_id"])), (["Erika Musterfrau"], "Neue AG"))
    same("früherer Arbeitgeber", k.db.execute("SELECT count(*) FROM zugehoerig WHERE person_id = ? AND ends_on IS NOT NULL", (p["id"],)).fetchone()[0], 1)


@case
def stale(k):
    """A value that changed after the user looked at it is left alone."""
    fill(k)
    e = by(look(k))["Dr. Erika Musterfrau"]
    k.save("person", {"telefon": T + " 88"}, e["same"]["id"])
    r = I.apply(k, I.parse(IPHONE.encode()), {e["key"]: {"fields": {"telefon": T + " 1"}, "old": {"telefon": T + " 77"}}})
    same("überschrieben", (k.find("Erika Musterfrau", "person")[1]["telefon"], len(r["left"])), (T + " 88", 1))


@case
def back(k):
    """Undo restores the state before, later changes stay."""
    fill(k)
    state = lambda: [(t, sorted((x["name"], repr({f: v for f, v in k.view(t, x).items() if f != "geaendert"})) for x in k.rows(t))) for t in ("person", "organisation")]
    before = state()
    r = take_some(k)
    same("nicht zurückgenommen", I.undo(k, r["log"]), 0)
    same("Stand davor", state(), before)
    same("fremder Eintrag", (I.undo(k, [1]), state()), (0, before))
    r = take_some(k)
    k.save("person", {"funktion": "Vertrieb"}, k.find("Kim Neumann", "person")[1]["id"])
    same("später geändert bleibt", (I.undo(k, r["log"]) > 0, "Kim Neumann" in names(k, "person")), (True, True))


@case
def many(k):
    """A large address book stays fast."""
    import time
    fill(k)
    text = "".join("BEGIN:VCARD\nVERSION:3.0\nN:Name%d;Vor%d;;;\nORG:Firma %d\nTEL:%s %d\nEND:VCARD\n" % (i, i % 50, i % 200, T, i) for i in range(3000))
    t = time.time()
    d = look(k, text)
    same("Anzahl", len(d["items"]), 3000)
    r = I.apply(k, I.parse(text.encode()), {i["key"]: {"organisation": i["org"], "fields": {}} for i in d["items"]})
    same("übernommen", (len(r["new"]), r["left"]), (3000, []))
    same("Dauer unter 60 s", time.time() - t < 60, True)
    print("       %.1f s für 3000 Kontakte" % (time.time() - t))


def main():
    bad = 0
    for f in [f for f in CASES if not sys.argv[1:] or f.__name__ in sys.argv[1:]]:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "System").mkdir()
            k = K.Kern(Path(d), create=True)
            try:
                f(k)
                print("ok     %s" % f.__name__)
            except Exception:
                bad += 1
                print("FEHLER %s\n%s" % (f.__name__, traceback.format_exc()))
            finally:
                k.close()
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
