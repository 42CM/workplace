"""Contacts from an address book (from 2.15.0): reads a vCard file (iPhone, iCloud, Mac, Google) or a CSV file (Outlook, Google) and proposes
what is new or different. Nothing is saved without the user's confirmation.

    parse(data)                     bytes of a file -> cards, no database needed
    look(k, cards, me)              reads only: what is new, what is missing, what differs, what is unclear
    apply(k, cards, take, no, me)   writes what was confirmed, nothing else

The database holds. Empty fields are proposed as additions, a different value is shown beside the current one and never chosen in advance.
Private details stay outside: home address, birthday, note and photo of a card are not read. No AI and no network is used here.
What was turned down is remembered with a fingerprint, not with the name (task_match.refuse_imports).
"""
import csv
import hashlib
import io
import quopri
import re

import kern as K
import task_match
from vault_import import ORG_WORD, _core, _kind_word

MAX_CARDS = 20000
MARK = "Aus dem Adressbuch: "       # every entry of the log starts with it, so that an import can be taken back
PERSON_FIELDS = ("organisation", "funktion", "email", "telefon")
ORG_FIELDS = ("telefon", "email", "website", "adresse")
TITLE = re.compile(r"^((?:(?:Prof|Dr|Dipl)\.?(?:-[A-Za-z]+\.?)?|h\.\s?c\.|med\.|jur\.|phil\.|rer\.|nat\.|Ing\.|MdB|MdL)\s*)+$", re.I)
RANK = {"work": 0, "mobile": 1, "other": 2, "home": 3}          # which number or address comes first when there are several


class Unreadable(Exception):
    """The file is no address book. The text is meant for people."""


# ---------------------------------------------------------------- reading a file
def _decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")         # classic Outlook on Windows


def _line(s, n=300):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def digits(phone):
    """A phone number for comparing: national, "+49 (0)…" and "0049…" spellings are the same."""
    s = re.sub(r"\(0\)", "", str(phone or ""))
    plus, s = s.strip().startswith("+"), re.sub(r"\D", "", s)
    if not plus and s.startswith("00"):
        plus, s = True, s[2:]
    return s if plus else "49" + s[1:] if s.startswith("0") else s


def _add(card, field, value, kind):
    value, same = _line(value, 120), digits if field == "phones" else str.casefold
    if not value or field == "emails" and not K.EMAIL_RE.match(value) or field == "phones" and len(digits(value)) < 5:
        return
    old = next((x for x in card[field] if same(x["value"]) == same(value)), None)
    if not old:
        card[field].append({"value": value, "kind": kind})
    elif RANK[kind] < RANK[old["kind"]]:
        old["kind"] = kind


def _card():
    return {"name": "", "organisation": "", "funktion": "", "emails": [], "phones": [], "website": "", "adresse": "", "company": False, "full": False}


def _done(card):
    """Order, and a card without a person's name is a company."""
    for f in ("emails", "phones"):
        card[f].sort(key=lambda x: RANK[x["kind"]])
    org = card["organisation"] = K.clean(card["organisation"], 120)
    card["name"], card["funktion"] = K.clean(card["name"], 120), _line(card["funktion"], 120)
    if org and (not card["name"] or K.fold(card["name"]) == K.fold(org)) or not org and not card["full"] and ORG_WORD.search(card["name"]):
        card["company"] = True                  # many companies stand in a phone under the first name only
    if card["company"]:
        card["name"], card["organisation"] = org or card["name"], ""
    else:
        card["website"] = card["adresse"] = ""          # may be private, a person has no field for it
    return card if card["name"] else None


def _name(prefix, given, middle, family, shown=""):
    given, family, prefix = _line(given, 80), _line(family, 80), _line(prefix, 40)
    if given and family:
        return " ".join(x for x in (prefix if TITLE.match(prefix) else "", given, _line(middle, 40), family) if x)
    shown = _line(shown, 120)
    m = re.match(r"^([^,]+),\s*([^,]+)$", shown)
    return "%s %s" % (m[2], m[1]) if m else shown or given or family


def _split(value, sep=";"):
    """Parts of a value, a backslash protects the separator."""
    out, cur, i = [], "", 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value):
            i += 1
            cur += "\n" if value[i] in "nN" else value[i]
        elif ch == sep:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    return out + [cur]


def _properties(text):
    """(group, name, {parameter: values}, value) for every line of a vCard, versions 2.1 to 4.0."""
    lines = []
    for raw in re.split(r"\r\n|\r|\n", text):
        soft = lines and lines[-1].endswith("=") and re.match(r"^[^:]*QUOTED-PRINTABLE", lines[-1], re.I)
        if soft:
            lines[-1] = lines[-1][:-1] + raw.lstrip(" \t") if raw[:1] in (" ", "\t") else lines[-1][:-1] + raw
        elif raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    for line in lines:
        m = re.match(r'^(?:([\w-]+)\.)?([\w-]+)((?:;(?:[^":;]|"[^"]*")*)*):(.*)$', line, re.S)
        if not m:
            continue
        par = {}
        for p in re.findall(r';((?:[^";]|"[^"]*")+)', m[3]):
            key, eq, v = p.partition("=")
            key, v = (key, v) if eq else ("TYPE", key)          # 2.1 writes TEL;WORK;VOICE:
            par.setdefault(key.strip().upper(), []).extend(x.strip().strip('"').lower() for x in v.strip('"').split(","))
        value, how = m[4], par.get("ENCODING", []) + par.get("TYPE", [])
        if "quoted-printable" in how:
            raw = quopri.decodestring(value.encode("utf-8"))
            try:
                value = raw.decode((par.get("CHARSET") or ["utf-8"])[0])
            except (UnicodeDecodeError, LookupError):
                value = raw.decode("cp1252", "replace")
        yield (m[1] or "").lower(), m[2].upper(), par, value


def _kind(types, label=""):
    t, label = set(types), label.casefold()
    if t & {"work", "main"} or re.search(r"work|arbeit|dienst|büro|office|geschäft|firma", label):
        return "work"
    if t & {"home"} or re.search(r"home|privat", label):
        return "home"
    return "mobile" if t & {"cell", "iphone"} or re.search(r"mobil|iphone|handy|cell", label) else "other"


def _vcards(text):
    out, card, rows = [], None, []
    for group, name, par, value in _properties(text):
        if name == "BEGIN" and value.strip().upper() == "VCARD":
            card, rows = _card(), []
        elif card is None:
            continue
        elif name != "END":
            if name in ("N", "FN", "ORG", "TITLE", "ROLE", "TEL", "EMAIL", "URL", "ADR", "X-ABLABEL", "X-ABSHOWAS", "KIND", "X-ADDRESSBOOKSERVER-KIND"):
                rows.append((group, name, par, value))
        elif value.strip().upper() == "VCARD":
            done = _done(_vcard(card, rows)) if not any(n.endswith("KIND") and v.strip().lower() == "group" for _, n, _, v in rows) else None
            if done:
                out.append(done)
            card = None
            if len(out) > MAX_CARDS:
                raise Unreadable("Die Datei enthält mehr als %d Kontakte. Bitte in mehreren Dateien exportieren." % MAX_CARDS)
    return out


def _vcard(card, rows):
    labels = {g: v for g, n, _, v in rows if n == "X-ABLABEL" and g}
    first, n = {}, [""] * 5
    for group, name, par, value in rows:
        types = par.get("TYPE", [])
        kind = _kind(types, labels.get(group, ""))
        if name == "N" and not any(n):
            n = (_split(value) + [""] * 5)[:5]
        elif name == "TEL" and not {"fax", "pager"} & set(types) and "fax" not in labels.get(group, "").casefold():
            _add(card, "phones", re.sub(r"^tel:", "", _split(value, "\0")[0], flags=re.I).split(";")[0], kind)
        elif name == "EMAIL":
            _add(card, "emails", re.sub(r"^mailto:", "", _split(value, "\0")[0], flags=re.I), kind)
        elif name == "ADR" and kind != "home" and "ADR" not in first:
            a = [_line(x) for x in (_split(value) + [""] * 7)[:7]]
            first["ADR"] = ", ".join(x for x in (a[2], ("%s %s" % (a[5], a[3])).strip()) if x)
        elif name in ("FN", "ORG", "TITLE", "ROLE", "URL", "X-ABSHOWAS", "KIND") and value.strip():
            first.setdefault(name, value)
    org = [_line(x) for x in _split(first.get("ORG", ""))]
    card.update(full=bool(n[0].strip() and n[1].strip()), name=_name(n[3], n[1], n[2], n[0], _split(first.get("FN", ""), "\0")[0]), organisation=org[0], website=_line(_split(first.get("URL", ""), "\0")[0]), adresse=first.get("ADR", ""),
                funktion=_split(first.get("TITLE") or first.get("ROLE") or "", "\0")[0] or next((x for x in org[1:] if x), ""),
                company=first.get("X-ABSHOWAS", "").strip().upper() == "COMPANY" or first.get("KIND", "").strip().lower() == "org")
    return card


# Column headings, compared without punctuation. Outlook writes them in the language of its interface.
COLUMNS = {"name": "name|vollständiger name|full name|display name|anzeigename|file as", "prefix": "anrede|title|name prefix|titel", "given": "vorname|first name|given name",
           "middle": "weitere vornamen|zweiter vorname|middle name|additional name", "family": "nachname|last name|family name|surname", "organisation": "firma|company|organization name|organization 1 name|organisation|unternehmen",
           "funktion": "position|job title|organization title|organization 1 title|funktion", "department": "abteilung|department|organization department|organization 1 department", "website": "webseite|web page|website 1 value|website",
           "street": "straße geschäftlich|business street", "zip": "postleitzahl geschäftlich|business postal code", "city": "ort geschäftlich|business city"}
EMAIL_COLUMN = re.compile(r"^(e ?mail( adresse| address)?|e ?mail \d( adresse| address| value)?|email)$")
PHONES = ((re.compile(r"fax|telex|pager|isdn|rückmeldung|callback|radio|tty"), None), (re.compile(r"^((telefon|phone) (geschäftlich|firma|business)|(business|company main) phone)( \d)?$"), "work"),
          (re.compile(r"^(mobiltelefon|mobile phone|mobil|handy)( \d)?$"), "mobile"), (re.compile(r"^(telefon privat|home phone)( \d)?$"), "home"),
          (re.compile(r"^(telefon|phone|weiteres telefon|other phone|haupttelefon|primary phone|phone \d value|telefonnummer)$"), "other"))


def _heading(h):
    return re.sub(r"[^a-zäöüß0-9]+", " ", str(h or "").casefold()).strip()


def _table(text):
    m = re.match(r"^sep=(.)\s*\n", text.replace("\r\n", "\n"), re.I)
    text = text.replace("\r\n", "\n").replace("\r", "\n")[m.end() if m else 0:]
    first = text.partition("\n")[0]
    rows = csv.reader(io.StringIO(text), delimiter=m[1] if m else max(",;\t", key=first.count))
    try:
        heads = [_heading(h) for h in next(rows, [])]
        at = {f: next((i for w in words.split("|") for i, h in enumerate(heads) if h == w), None) for f, words in COLUMNS.items()}
        mails = [i for i, h in enumerate(heads) if EMAIL_COLUMN.match(h)]
        phones = [(i, k) for i, h in enumerate(heads) for k in [next((k for rx, k in PHONES if rx.search(h)), None)] if k]
        if at["given"] is None and at["family"] is None and at["name"] is None or not (mails or phones or at["organisation"] is not None):
            raise Unreadable("In dieser Datei stehen keine Spalten für Kontakte. work/place liest den Export aus Outlook oder Google (CSV) und vCard-Dateien (.vcf).")
        out = []
        for row in rows:
            v = lambda f: row[at[f]].strip() if at[f] is not None and at[f] < len(row) else ""
            label = lambda i: _kind([], row[i - 1]) if heads[i].endswith("value") and i and i - 1 < len(row) else ""
            card = _card()
            for i in mails:
                _add(card, "emails", row[i] if i < len(row) else "", label(i) or "other")
            for i, kind in phones:
                if i < len(row) and not re.search("fax", row[i - 1] if heads[i].endswith("value") and i else "", re.I):
                    for x in row[i].split(" ::: "):         # Google puts several numbers into one cell
                        _add(card, "phones", x, label(i) or kind)
            card.update(full=bool(v("given") and v("family")), name=_name(v("prefix"), v("given"), v("middle"), v("family"), v("name")), organisation=v("organisation"), funktion=v("funktion") or v("department"), website=v("website"),
                        adresse=", ".join(x for x in (_line(v("street")), ("%s %s" % (v("zip"), v("city"))).strip()) if x))
            if _done(card):
                out.append(card)
            if len(out) > MAX_CARDS:
                raise Unreadable("Die Datei enthält mehr als %d Kontakte. Bitte in mehreren Dateien exportieren." % MAX_CARDS)
        return out
    except csv.Error:
        raise Unreadable("Die CSV-Datei ist beschädigt und lässt sich nicht lesen. Bitte neu exportieren.")


def parse(data):
    """Cards of a file. The content decides, not the ending of the name."""
    if data[:4] in (b"PK\x03\x04", b"\xd0\xcf\x11\xe0") or data[:4] == b"!BDN":
        raise Unreadable("Das ist keine CSV- oder vCard-Datei. In Outlook bitte „Durch Trennzeichen getrennte Werte“ (CSV) wählen, nicht Excel oder .pst.")
    text = _decode(data)
    cards = _vcards(text) if re.search(r"^\s*BEGIN:VCARD", text, re.I | re.M) else _table(text)
    if not cards:
        raise Unreadable("In dieser Datei stehen keine Kontakte.")
    return cards


# ---------------------------------------------------------------- comparing
def bare(name):
    """A name without titles, for comparing."""
    return " ".join(x for x in K.name_parts(name) if x) or K.fold(name)


def _org_like(a, b):
    return bool(_core(a)) and _core(a) == _core(b) and (not _kind_word(a) or not _kind_word(b) or _kind_word(a) == _kind_word(b))


def _union(cards):
    """The same contact twice in one file (iCloud and a second account) becomes one. Two people of the same name stay two."""
    out, by = [], {}
    for c in cards:
        same = by.setdefault((c["company"], bare(c["name"])), [])
        old = next((o for o in same if not o["organisation"] or not c["organisation"] or _org_like(o["organisation"], c["organisation"]) or K.fold(o["organisation"]) == K.fold(c["organisation"])
                    or {x["value"].casefold() for x in o["emails"]} & {x["value"].casefold() for x in c["emails"]}), None)
        if not old:
            c = dict(c, emails=[dict(x) for x in c["emails"]], phones=[dict(x) for x in c["phones"]])
            same.append(c)
            out.append(c)
            continue
        for f in ("emails", "phones"):
            for x in c[f]:
                _add(old, f, x["value"], x["kind"])
            old[f].sort(key=lambda x: RANK[x["kind"]])
        for f in ("organisation", "funktion", "website", "adresse"):
            old[f] = old[f] or c[f]
    return out


def _key(*parts):
    return "contact:" + hashlib.sha1("|".join(K.fold(p) for p in parts).encode("utf-8")).hexdigest()[:20]


class Look:
    def __init__(self, k, me=()):
        self.k, self.me, self.no = k, {bare(n) for n in me if n}, task_match.refused_imports(k)
        self.orgs = k.rows("organisation")
        self.people = [k.view("person", r) | {"id": r["id"]} for r in k.rows("person")]
        self.gone = {(t, bare(r["name"])) for t in ("person", "organisation") for r in k.rows(t, True) if r["geloescht"]}
        self.by_name, self.by_mail, self.by_phone, self.by_first = {}, {}, {}, {}
        for p in self.people:
            for n in [p["name"]] + p["alias"]:
                self.by_name.setdefault(bare(n), p)
            if p["email"]:
                self.by_mail.setdefault(p["email"].casefold(), []).append(p)
            if digits(p["telefon"]):
                self.by_phone.setdefault(digits(p["telefon"]), []).append(p)
            self.by_first.setdefault(K.name_parts(p["name"])[0], []).append(p)

    def org(self, name):
        """(name in the database or „“, similar names)"""
        r = self.k.find(name, "organisation")[1] if name else None
        r = r or next((o for o in self.orgs if name and o["kurz"] and K.fold(o["kurz"]) == K.fold(name)), None)
        return (r["name"], []) if r else ("", [o["name"] for o in self.orgs if name and _org_like(o["name"], name)][:5])

    def person(self, c):
        """(who this is, how sure). Sure is only the same name that nothing speaks against."""
        p = self.by_name.get(bare(c["name"]))
        mails, phones = {x["value"].casefold() for x in c["emails"]}, {digits(x["value"]) for x in c["phones"]}
        if p:
            other = c["organisation"] and p["organisation"] and not self._works_at(p, c["organisation"])
            proof = p["email"].casefold() in mails or p["telefon"] and digits(p["telefon"]) in phones
            return p, not other or bool(proof)
        mine = set(bare(c["name"]).split())
        near = [p for m in mails for p in self.by_mail.get(m, [])] + [p for d in phones for p in self.by_phone.get(d, [])]
        p = next((p for p in near if mine & set(bare(p["name"]).split())), None)        # a shared address or switchboard alone says nothing
        p = p or next((p for p in self.by_first.get(K.name_parts(c["name"])[0], []) if K.namen_aehnlich(p["name"], c["name"])), None)
        return p, False

    def _works_at(self, p, name):
        found = self.org(name)[0] or name
        return any(K.fold(found) == K.fold(o) or _org_like(found, o) for o in [p["organisation"]] + [w.split(": ")[0] for w in p["weitere"]] if o)

    def diff(self, c, have):
        """What the card knows more or says differently: [{field, old, options, key}]"""
        out, rid = [], have["id"]
        for f, L in (("email", c["emails"]), ("telefon", c["phones"])):
            same = digits if f == "telefon" else str.casefold
            if L and same(have[f]) not in [same(x["value"]) for x in L]:
                out.append({"field": f, "old": have[f], "options": [x["value"] for x in L], "kinds": [x["kind"] for x in L]})
        if c["company"]:
            out += [{"field": f, "old": have[f], "options": [c[f]]} for f in ("website", "adresse") if c[f] and not have[f]]
        else:
            org, role = c["organisation"], c["funktion"]
            moved = org and not self._works_at(have, org)
            if moved:
                found, like = self.org(org)
                out.append({"field": "organisation", "old": have["organisation"], "options": [found] if found else [org] + like, "known": bool(found)})
            if role and K.fold(role) != K.fold(have["funktion"]) and (moved or not org or not have["organisation"] or K.fold(self.org(org)[0] or org) == K.fold(have["organisation"]) or _org_like(org, have["organisation"])):
                out.append({"field": "funktion", "old": have["funktion"], "options": [role]})
        for d in out:
            d["key"] = _key("field", rid, d["field"], *sorted(d["options"]))
        return [dict(d, no=d["key"] in self.no) for d in out]

    def item(self, c):
        kind = "organisation" if c["company"] else "person"
        it = {"key": _key(kind, bare(c["name"]), c["organisation"]), "kind": kind, "name": c["name"], "emails": c["emails"], "phones": c["phones"], "funktion": c["funktion"], "website": c["website"], "adresse": c["adresse"],
              "org": c["organisation"], "org_known": "", "org_like": [], "same": None, "diff": [], "group": ""}
        it["no"] = it["key"] in self.no or (kind, bare(c["name"])) in self.gone
        if c["company"]:
            found, like = self.org(c["name"])
            r = self.k.find(found or (like or [""])[0], "organisation")[1]
            sure = bool(found)
            have = self.k.view("organisation", r) | {"id": r["id"]} if r else None
        else:
            it["org_known"], it["org_like"] = self.org(c["organisation"])
            have, sure = self.person(c)
        if have:
            it["diff"] = self.diff(c, have)
            it["same"] = {"id": have["id"], "name": have["name"], "text": " · ".join(x for x in (have.get("funktion"), have.get("organisation"), have["email"]) if x)}
            if sure:
                it["no"] = bool(it["diff"]) and all(d["no"] for d in it["diff"])
                it["group"] = "known" if not it["diff"] else "change" if any(d["old"] for d in it["diff"]) else "more"
                return it
            it["group"], it["free"] = "ask", self.free(c)
            return it
        taken = self.k._name_owner(c["name"])[0]
        if kind == "person" and len(c["name"].split()) < 2 or taken:
            it["group"], it["free"] = "name", self.free(c) if taken else ""
        elif kind == "organisation":
            it["group"] = "company"
        else:
            it["group"] = "new" if it["org_known"] else "new_org" if c["organisation"] else "private"
        return it

    def free(self, c):
        """A name that is still free, for a second person of the same name."""
        n = c["name"]
        return n if not self.k._name_owner(n)[0] else K.clean("%s (%s)" % (n, c["organisation"] or "2"), 120)


def look(k, cards, me=()):
    """{"items", "same": how many are known and unchanged, "total"}. Reads only."""
    L, items, same, keys, names = Look(k, me), [], 0, set(), set()
    for c in _union(cards):
        if bare(c["name"]) in L.me:
            continue                            # the own card of the phone
        it = L.item(c)
        if it["key"] in keys:
            continue
        keys.add(it["key"])
        if it["group"] in ("new", "new_org", "private", "company"):
            if K.fold(it["name"]) in names:     # two people of the same name in one address book
                it["group"], it["free"] = "name", K.clean("%s (%s)" % (it["name"], it["org"] or "2"), 120)
            names.add(K.fold(it["name"]))
        if it["group"] == "known":
            same += 1
        else:
            items.append(it)
    return {"items": sorted(items, key=lambda x: K.fold(x["name"])), "same": same, "total": len(cards), "orgs": sorted((o["name"] for o in L.orgs), key=K.fold)}


# ---------------------------------------------------------------- writing
def apply(k, cards, take, no=(), me=()):
    """take: {key: {"same": "yes" | "no", "name", "organisation", "fields": {field: value}}}, only what is named there is written. no: keys that shall not come
    again. The comparison runs once more: a value that changed since the user looked at it is left alone. Returns {"new", "more", "left", "log"}."""
    seen = {it["key"]: it for it in look(k, cards, me)["items"]}
    res, first = {"new": [], "more": [], "orgs": [], "left": [], "log": []}, k.db.execute("SELECT coalesce(max(nr), 0) FROM protokoll").fetchone()[0]

    def org(name, shown, like):
        """The organisation of a contact. A new one is created, because the user saw and confirmed it. When a similar one was chosen,
        the spelling of the address book becomes a further name of it, so that the same question does not come again."""
        name = K.clean(name, 120)
        r = k.find(name, "organisation")[1] if name else None
        if name and not r:
            k.save("organisation", {"name": name, "art": "kontakt"}, None, MARK + "%s" % name)
            res["orgs"].append(name)
        if r and r["name"] in like and not k._name_owner(shown)[0]:
            k.save("organisation", {"alias": k.aliases(r["id"]) + [shown]}, r["id"], MARK + r["name"])
        return r["name"] if r else name

    def write(it, ans):
        fields, kind = {f: _line(v) for f, v in (ans.get("fields") or {}).items() if f in (PERSON_FIELDS if it["kind"] == "person" else ORG_FIELDS)}, it["kind"]
        if it["same"] and (it["group"] != "ask" or ans.get("same") == "yes"):
            data = {}
            for d in it["diff"]:
                v = fields.get(d["field"])
                if v and (v in d["options"] or d["field"] == "organisation") and str((ans.get("old") or {}).get(d["field"], "")) == d["old"]:
                    data[d["field"]] = org(v, it["org"], it["org_like"]) if d["field"] == "organisation" else v
            alias = [it["name"]] if it["group"] == "ask" and bare(it["name"]) != bare(it["same"]["name"]) and not k._name_owner(it["name"])[0] else []
            if alias:
                data["alias"] = k.aliases(it["same"]["id"]) + alias
            if not data:
                raise K.KernFehler("Der Kontakt hat sich inzwischen geändert. Bitte die Datei noch einmal lesen.") if fields else K.KernFehler("Nichts ausgewählt")
            k.save(kind, data, it["same"]["id"], MARK + "%s" % it["same"]["name"])
            return res["more"].append(it["same"]["name"])
        if it["group"] == "ask" and ans.get("same") != "no":
            raise K.KernFehler("Die Rückfrage ist noch offen")
        name = K.clean(ans.get("name") or it.get("free") or it["name"], 120)
        data = {f: v for f, v in fields.items() if v and f != "organisation"}
        data["name"] = name
        if kind == "organisation":
            data["art"] = "kontakt"
        else:
            k._validate("person", {"name": name})           # before an organisation is created for it
            if ans.get("organisation"):
                data["organisation"] = org(ans["organisation"], it["org"], it["org_like"])
        k.save(kind, data, None, MARK + "%s" % name)
        res["new"].append(name)
        if K.fold(name) != K.fold(it["name"]):
            settled.append(it["key"])                       # under another name: the card would raise the same question again

    settled = []
    with K._lock, k._tx():
        for key, ans in take.items():
            it = seen.get(key)
            if not it:
                res["left"].append({"name": "", "text": "Der Kontakt ist inzwischen bekannt"})
                continue
            k.db.execute("SAVEPOINT contact")
            n = {f: len(res[f]) for f in ("new", "more", "orgs")}
            try:
                write(it, ans if isinstance(ans, dict) else {})
                k.db.execute("RELEASE contact")
            except K.KernFehler as ex:
                k.db.execute("ROLLBACK TO contact")
                k.db.execute("RELEASE contact")
                for f, x in n.items():
                    del res[f][x:]
                res["left"].append({"name": it["name"], "text": str(ex)})
        known = {it["key"]: it["kind"] for it in seen.values()} | {d["key"]: it["kind"] for it in seen.values() for d in it["diff"]}
        task_match.refuse_imports(k, [(x, known[x], "Kontakt aus dem Adressbuch") for x in no if x in known and x not in take] + [(x, known[x], "Kontakt aus dem Adressbuch") for x in settled], [x for x in take if x not in settled] + [d["key"] for x in take if x in seen for d in seen[x]["diff"] if d["key"] not in no])
    res["log"] = [r[0] for r in k.db.execute("SELECT nr FROM protokoll WHERE nr > ? AND typ IN ('person', 'organisation') ORDER BY nr", (first,))]
    return res


def undo(k, log):
    """Takes a whole import back, the newest entry first. What was changed since stays. Returns the number of entries that stayed."""
    left = 0
    for nr in sorted({int(x) for x in log}, reverse=True):
        r = k.protokoll_eintrag(nr)
        if not r or not str(r["text"]).startswith(MARK):
            continue
        try:
            k.undo(nr)
        except K.KernFehler:
            left += 1
    return left
