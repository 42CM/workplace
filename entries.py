"""Eingabefenster für Person, Aufgabe, Termin, Organisation und Projekt (ab 2.24.0, web/entry-windows.js): was ein Fenster zum Zeichnen braucht,
die Frage nach fast gleichen Namen und eine neue Person mit allen Zuordnungen in einem Schritt. Gespeichert wird hier keine eigene Angabe."""
import cockpit as c
import kern as K
import project_plan


class SimilarNames(c.Conflict):
    """The request would create a person or an organisation whose name is close to a known one.
    names: [{"name": typed, "like": [known names]}], for an organisation with "typ": "organisation"."""

    def __init__(self, names):
        super().__init__("Gibt es diese %s schon? " % ("Organisation" if names[0].get("typ") else "Person") + "; ".join("%s: %s" % (x["name"], ", ".join(x["like"])) for x in names))
        self.names = names


def new_names(path, req):
    """Names of the people a request may create. This is the one list of ways, every new way belongs here (regeltest.py, SimilarNames)."""
    d = req.get("data") if isinstance(req.get("data"), dict) else {}
    out = list(req["neu"]) if isinstance(req.get("neu"), list) else []
    if path == "/api/v3/person/save" and req.get("create"):
        out.append(req.get("name"))
    elif path == "/api/v2/wp/act" and req.get("op") == "person_add":
        out.append(req.get("name"))
    elif path == "/api/v3/kern/do" and req.get("op") == "save" and req.get("typ") == "person" and not req.get("id"):
        out.append(d.get("name"))
    elif path == "/api/v3/luecken/save":
        out += [n for x in req.get("rows") or [] if isinstance(x, dict) for n in x.get("neu") or []]
    return list(dict.fromkeys(K.clean(n, 120) for n in out if isinstance(n, str) and n.strip()))


def new_orgs(path, req):
    """Names of the organisations a request may create, the one list of ways like new_names."""
    d, name = req.get("data") if isinstance(req.get("data"), dict) else {}, None
    if path == "/api/v3/org/save" and req.get("create") or path == "/api/v2/wp/act" and req.get("op") == "kunde_new":
        name = req.get("name")
    elif path == "/api/v3/kern/do" and req.get("op") == "save" and req.get("typ") == "organisation" and not req.get("id"):
        name = d.get("name")
    elif path == "/api/v3/person/save" and req.get("create") and req.get("side"):        # save_person creates it with its side
        name = req.get("organisation")
    return [K.clean(name, 160)] if isinstance(name, str) and name.strip() else []


def similar(k, names, sure=()):
    """Who of these is new and nearly called like somebody known? sure: names the user confirmed as somebody else."""
    sure, people, out = {K.fold(str(n)) for n in sure}, None, []
    for n in names:
        if K.fold(n) in sure or k.find(n, "person")[1]:
            continue
        people = k.rows("person") if people is None else people
        like = [p["name"] for p in people if K.namen_aehnlich(n, p["name"], leer=True)]
        if like:
            out.append({"name": n, "like": like[:4]})
    return out


def check_names(k, path, req):
    ok = req.get("names_ok") if isinstance(req.get("names_ok"), list) else ()
    found = similar(k, new_names(path, req), ok)
    for n in new_orgs(path, req):
        like = [] if K.fold(n) in {K.fold(str(x)) for x in ok} else k.like_org(n)
        if like:
            found.append({"name": n, "like": like[:4], "typ": "organisation"})
    if found:
        raise SimilarNames(found)


# ---------------------------------------------------------------- organisation
def known_org(k, path, req):
    """The answer to "is it this one?" was yes: the known organisation is meant, only its empty fields are filled. None if that was not asked."""
    same = req.get("same_as") if isinstance(req.get("same_as"), dict) else {}
    if path == "/api/v3/person/save":
        return None
    name = next((n for n in new_orgs(path, req) if n in same.values()), None)
    hit = name and k.find(name, "organisation")[1]
    if not hit:
        return None
    d = next((req[x] for x in ("data", "fields") if isinstance(req.get(x), dict)), req)
    add = {f: d[f] for f in K.ORG_FILL if str(d.get(f) or "").strip() and not str(hit[f] or "").strip()}
    art = d.get("art") or ("kunde" if req.get("op") == "kunde_new" else "")
    if hit["art"] == "kontakt" and art not in ("", "kontakt"):
        add["art"] = art
    if add:
        k.save("organisation", add, hit["id"])
    return {"ok": True, "id": hit["id"], "name": hit["name"], "kunde": hit["name"], "created": False}


# ---------------------------------------------------------------- person
SIDE_ART = {"client": "kunde", "partner": "partner", "own": "intern"}


def save_person(k, f):
    """A new person with organisations and, if a project is given, a place in its team. Somebody known keeps what is there: organisation,
    project and empty fields are added, "kept" names the fields that already say something else."""
    f = {x: v if isinstance(v, list) else str(v or "").strip() for x, v in f.items()}
    name, more = K.clean(f.get("name"), 120), f.get("weitere") or []
    with K._lock, k._tx():
        hit, kept = k.find(name, "person")[1], []
        if f.get("side") and f.get("organisation") and not k.find(f["organisation"], "organisation")[1]:       # named with its side: enough for a new organisation
            k.save("organisation", {"name": f["organisation"], "art": SIDE_ART.get(f["side"], "kontakt")})
        if hit:
            rid, now = hit["id"], k.view("person", hit)
            for org, role in [(f.get("organisation"), f.get("funktion"))] + [tuple(x.strip() for x in str(o).partition(":")[::2]) for o in more]:
                if org:
                    k.zuordnen(rid, org, role or None)
            add = {x: f[x] for x in ("email", "telefon", "notiz") if f.get(x) and not str(now.get(x) or "").strip()}
            if f.get("funktion") and not f.get("organisation") and not now.get("funktion"):
                add["funktion"] = f["funktion"]
            kept = [K.LABELS[x] for x in ("email", "telefon", "notiz") if f.get(x) and str(now.get(x) or "").strip() not in ("", f[x])]
            if add:
                k.save("person", add, rid)
        else:
            rid = k.save("person", dict({x: f[x] for x in ("funktion", "organisation", "weitere", "email", "telefon", "notiz") if f.get(x)}, name=name))
        name = k.get("person", rid)["name"]
        if f.get("project"):
            project_plan.save(k, f["project"], "team_member", {"person_id": name, **{x: f[x] for x in ("side", "role") if f.get(x)}})
    return {"ok": True, "id": rid, "name": name, "created": not hit, "kept": kept}


# ---------------------------------------------------------------- what a window shows
def names_of(k, typ):
    return sorted((r["name"] for r in k.rows(typ) if r.get("name")), key=str.lower)


def strands(k):
    """Strands of every project, by name of the project."""
    out = {}
    for p, sid, n in k.db.execute("SELECT p.name, s.id, s.name FROM strand s JOIN projekt p ON p.id = s.projekt_id WHERE s.deleted IS NULL AND p.geloescht IS NULL ORDER BY s.position, s.name"):
        out.setdefault(p, []).append([sid, n])
    return out


def window(k, typ, row):
    """Fields, words and choices for one window."""
    out = {"row": row, "fields": K.FIELDS.get(typ) or [], "labels": K.LABELS, "art_labels": K.ART_LABELS, "names": {t: names_of(k, t) for t in ("projekt", "organisation")}}
    if typ == "aufgabe":
        out["strands"] = strands(k)
    return out
