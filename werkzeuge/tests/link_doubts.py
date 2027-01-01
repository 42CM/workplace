"""Records that contradict the notes or each other. Only suggestions with their evidence: nothing here writes into a database or a note.

Helper of linktest.py. Fixed rules without AI, and each one has to be able to name the place that made it doubt.
"""
import collections
import difflib
import re
import types

import link_reader as R

SIGN = re.compile(r"🆔\s*A-(\d+)(?!\w)")
DONE = "Abgeschlossen"
MAIL_ANY = {"gmail.com", "gmx.de", "gmx.net", "web.de", "outlook.com", "outlook.de", "hotmail.com", "t-online.de", "icloud.com", "posteo.de", "mailbox.org"}


def words(name):
    return frozenset(re.findall(r"\w+", R.flat(name)))


def alike(a, b):
    """Two names that may mean the same person: other order, initial instead of first name, or one typing error."""
    x, y = R.flat(a).replace(",", "").split(), R.flat(b).replace(",", "").split()
    if sorted(x) == sorted(y):
        return True
    if len(x) < 2 or len(y) < 2:
        return False
    if x[-1] == y[-1]:
        s, t = x[0].rstrip("."), y[0].rstrip(".")
        return s != t and (len(s) == 1 or len(t) == 1) and s[0] == t[0] or min(len(s), len(t)) > 3 and difflib.SequenceMatcher(None, s, t).ratio() >= 0.85
    return x[0] == y[0] and min(len(x[-1]), len(y[-1])) > 5 and difflib.SequenceMatcher(None, x[-1], y[-1]).ratio() >= 0.9


def look(names, entries, met, today):
    """[{kind, key, text, suggestion, evidence}]"""
    out = []
    org, person, project = (lambda i: (names.orgs.get(i) or {}).get("name", "?")), (lambda i: (names.people.get(i) or {}).get("name", "?")), (lambda i: (names.projects.get(i) or {}).get("name", "?"))

    def add(kind, ids, text, suggestion, evidence):
        out.append({"kind": kind, "key": "data|%s|%s" % (kind, ids), "text": text, "suggestion": suggestion, "evidence": evidence})
    employer = collections.defaultdict(set)
    for o, staff in names.staff.items():
        for p in staff:
            employer[p].add(o)
    for p, L in names.firms.items():
        for firm, paths in _group(L).items():
            hit = names.link.get(R.flat(firm))
            if hit and hit[0] == "org" and hit[1] not in employer[p]:
                add("Organisation einer Person", "%s-%s" % (p, hit[1]), "%s steht in Notizen mit „%s“, in den Kontakten mit %s." % (person(p), firm, " und ".join(sorted(map(org, employer[p]))) or "keiner Organisation"),
                    "Organisation prüfen.", "%d Notizen, zuletzt %s" % (len(paths), max(paths)))
    for p in names.people:
        if not employer[p]:
            add("Person ohne Organisation", p, "%s gehört zu keiner Organisation." % person(p), "Organisation eintragen.", "Kontakte")
        elif len(employer[p]) > 1:
            add("Person bei mehreren Organisationen", p, "%s gehört heute zu %s." % (person(p), " und ".join(sorted(map(org, employer[p])))), "Prüfen, ob beides noch stimmt.", "Kontakte")
    domain = {i: p["email"].rsplit("@", 1)[-1].casefold() for i, p in names.people.items() if "@" in (p.get("email") or "")}
    users = collections.defaultdict(collections.Counter)
    for p, d in domain.items():
        for o in employer[p]:
            users[d][o] += 1
    for p, d in domain.items():
        o, n = (users[d].most_common(1) or [(None, 0)])[0]
        if d not in MAIL_ANY and n >= 2 and o not in employer[p] and all(users[d][x] <= 1 for x in employer[p]):
            add("E-Mail passt nicht zur Organisation", p, "Die E-Mail-Adresse von %s endet wie die von %s." % (person(p), org(o)), "Organisation oder Adresse prüfen.", "%d andere Personen mit dieser Endung" % n)
    for kind, table in (("Person doppelt", names.people), ("Organisation doppelt", names.orgs)):
        L = sorted(table.values(), key=lambda x: x["name"])
        for i, a in enumerate(L):
            for b in L[i + 1:]:
                if alike(a["name"], b["name"]) if table is names.people else words(a["name"]) == words(b["name"]):
                    add(kind, "%s-%s" % (a["id"], b["id"]), "„%s“ und „%s“ sind vielleicht derselbe Eintrag." % (a["name"], b["name"]), "Zusammenführen, wenn es stimmt.", "Kontakte")
    folders = collections.defaultdict(lambda: collections.defaultdict(list))
    for i, p in names.projects.items():
        parts = p["note"].split("/")
        if len(parts) >= 4:
            folders[parts[-3]][p["kunde_id"]].append(i)
    for f, clients in folders.items():
        hit = names.link.get(R.flat(f)) or next((("org", o) for o in names.orgs if words(org(o)) == words(f)), None)
        usual = hit[1] if hit and hit[0] == "org" else max(clients, key=lambda c: len(clients[c]))
        for c, L in clients.items():
            if c != usual and (hit or len(clients[usual]) > len(L)):
                for i in L:
                    add("Projekt beim falschen Kunden", i, "%s liegt im Ordner „%s“, als Kunde ist %s eingetragen." % (project(i), f, org(c)), "Kunde des Projekts prüfen.", names.projects[i]["note"])
    ended = {i for i, p in names.projects.items() if p["phase"] == DONE}
    for i in ended:
        L = [e for e in entries if i in e.belongs and e.date > max(_before(today, 30), (names.projects[i].get("geaendert") or "")[:10])]
        later = [t for t in names.meetings if t["projekt_id"] == i and t["beginn"][:10] > today]
        if L or later:
            add("Projekt abgeschlossen, aber noch in Arbeit", i, "%s ist abgeschlossen, hat aber %d neue Einträge und %d kommende Termine." % (project(i), len(L), len(later)), "Status des Projekts prüfen.",
                ", ".join(sorted({e.path for e in L})[-2:]) or "Termin am " + later[0]["beginn"][:10])
    for t in names.meetings:
        if t["beginn"][:10] < _before(today, 60) or re.match(r".*\b(abgesagt|entfällt|cancell?ed)\b", t["titel"], re.I):
            continue
        hits = {i for k, i in names.of_text(t["titel"])[0] if k == "project"}
        if len(hits) == 1 and t["projekt_id"] not in hits:
            i = hits.pop()
            add("Termin beim falschen Projekt" if t["projekt_id"] else "Termin ohne Projekt", t["id"], "Der Termin „%s“ am %s nennt %s%s." % (t["titel"], t["beginn"][:10], project(i), ", steht aber bei " + project(t["projekt_id"]) if t["projekt_id"] else " und hat kein Projekt"),
                "Projekt des Termins prüfen.", "Titel des Termins")
    told = set()
    for e in entries:
        for nr in set(map(int, SIGN.findall(e.text))):
            home = names.task_home.get(nr)
            if home in names.projects and len(e.belongs) == 1 and home not in e.projects and nr not in told:
                told.add(nr)
                add("Aufgabe beim falschen Projekt", nr, "Aufgabe A-%d gehört zu %s, steht aber in einem Abschnitt zu %s." % (nr, project(home), project(next(iter(e.belongs)))), "Projekt der Aufgabe prüfen.", e.path)
    for t in names.open_tasks:
        days = ["%s-%02d-%02d" % (y, int(m), int(d)) for d, m, y in re.findall(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.(20\d\d)", t["text"] or "")]
        late = max(days + [x[:10] for x in (t["frist"], t["geplant"]) if x], default="")
        if late and late < _before(today, 90):
            add("Offene Aufgabe lange vorbei", t["nr"], "Aufgabe A-%d ist noch offen, ihr letztes Datum ist der %s." % (t["nr"], late), "Abhaken, neu planen oder löschen.", "Datenbank")
    for what, L, who in (("Anstellung", names.jobs, lambda r: org(r["organisation_id"])), ("Mitarbeit", names.teams, lambda r: project(r["projekt_id"]))):
        for r in L:
            if r["starts_on"] and r["ends_on"] and r["ends_on"] < r["starts_on"] and r["person_id"] in names.people:
                add("Ende vor Beginn", "%s-%s" % (r["person_id"], who(r)), "%s bei %s endet für %s vor dem Beginn." % (what, who(r), person(r["person_id"])), "Zeitraum prüfen.", "%s bis %s" % (r["starts_on"], r["ends_on"]))
    for path, day, said in names.dates:
        add("Datum der Notiz widerspricht sich", path, "Der Dateiname sagt %s, der Kopf der Notiz %s." % (day, said), "Datum im Kopf prüfen.", path)
    for path in sorted({e.path for e in entries if e.date > today and e.kind == "talk"}):
        add("Gespräch in der Zukunft", path, "Eine Gesprächsnotiz trägt ein Datum, das noch kommt.", "Datum prüfen.", path)
    for n, paths in names.unknown.items():
        if len(set(paths)) >= 3:
            near = next((p["name"] for p in names.people.values() if alike(p["name"], n)), "")
            add("Name ohne Kontakt", R.flat(n), "%s steht in %d Notizen, aber nicht in den Kontakten%s." % (n, len(set(paths)), ", dort gibt es „%s“" % near if near else ""),
                "Als weiteren Namen eintragen." if near else "Kontakt anlegen, wenn die Person wichtig ist.", "zuletzt " + max(paths))
    return out


def _group(L):
    out = collections.defaultdict(list)
    for k, v in L:
        out[k].append(v)
    return out


def _before(today, n):
    import datetime as dt
    return (dt.date.fromisoformat(today) - dt.timedelta(days=n)).isoformat()


def selftest():
    """Each rule once with a wrong record and everything once without: (name, good, detail)."""
    def world():
        n = types.SimpleNamespace()
        n.orgs = {"o1": {"id": "o1", "name": "Stadt Musterstadt"}, "o2": {"id": "o2", "name": "Landkreis Beispiel"}}
        n.people = {i: {"id": i, "name": x, "email": "%s@%s" % (i, d)} for i, x, d in (("p1", "Erika Musterfrau", "stadt.example.org"), ("p2", "Karla Beispielhaft", "stadt.example.org"), ("p3", "Olaf Erfunden", "kreis.example.org"))}
        n.staff = {"o1": {"p1", "p2"}, "o2": {"p3"}}
        n.projects = {i: {"name": x, "kunde_id": o, "note": "Projekte/%s/%s/%s.md" % (f, x, x), "phase": "Beauftragt"} for i, x, o, f in (("j1", "Datenplattform", "o1", "Musterstadt (Stadt)"), ("j2", "Leitbild", "o2", "Landkreis Beispiel"))}
        n.link = {R.flat(x["name"]): (k, i) for k, t in (("org", n.orgs), ("person", n.people), ("project", n.projects)) for i, x in t.items()}
        n.of_text = lambda t: ({("project", i) for i, p in n.projects.items() if p["name"] in t}, set())
        n.jobs, n.teams, n.meetings, n.task_home, n.unknown, n.firms, n.dates = [], [], [{"id": "t1", "titel": "Runde Datenplattform", "beginn": "2026-12-20T10:00", "projekt_id": "j1"}], {7: "j1"}, {"Selten Genannt": ["a.md"]}, {"p1": [("Stadt Musterstadt", "a.md")]}, []
        n.open_tasks = [{"nr": 7, "text": "Prüfen", "frist": "2026-12-20", "geplant": ""}]
        e = [types.SimpleNamespace(projects={"j1"}, belongs={"j1"}, date="2026-12-20", path="Tage/2026-12-20.md", text="- [ ] Prüfen 🆔 A-7", kind="daily")]
        return n, e
    cases = {
        "Organisation einer Person": lambda n, e: n.firms.update(p1=[("Landkreis Beispiel", "a.md")]),
        "Person ohne Organisation": lambda n, e: n.staff["o2"].clear(),
        "Person bei mehreren Organisationen": lambda n, e: n.staff["o2"].add("p1"),
        "E-Mail passt nicht zur Organisation": lambda n, e: n.people["p3"].update(email="p3" + "@" + "stadt.example.org"),
        "Person doppelt": lambda n, e: n.people.update(p4={"id": "p4", "name": "E. Musterfrau", "email": ""}),
        "Organisation doppelt": lambda n, e: n.orgs.update(o3={"id": "o3", "name": "Musterstadt (Stadt)"}),
        "Projekt beim falschen Kunden": lambda n, e: n.projects["j1"].update(kunde_id="o2"),
        "Projekt abgeschlossen, aber noch in Arbeit": lambda n, e: n.projects["j1"].update(phase=DONE),
        "Termin beim falschen Projekt": lambda n, e: n.meetings[0].update(projekt_id="j2"),
        "Termin ohne Projekt": lambda n, e: n.meetings[0].update(projekt_id=None),
        "Aufgabe beim falschen Projekt": lambda n, e: n.task_home.update({7: "j2"}),
        "Offene Aufgabe lange vorbei": lambda n, e: n.open_tasks[0].update(text="Termin am 12.5.2026 vorbereiten", frist=""),
        "Ende vor Beginn": lambda n, e: n.jobs.append({"person_id": "p1", "organisation_id": "o1", "starts_on": "2026-05-01", "ends_on": "2026-04-01"}),
        "Datum der Notiz widerspricht sich": lambda n, e: n.dates.append(("Tage/2026-12-20.md", "2026-12-20", "2026-12-02")),
        "Gespräch in der Zukunft": lambda n, e: e.append(types.SimpleNamespace(projects=set(), belongs=set(), date="2030-01-01", path="x.md", text="", kind="talk")),
        "Name ohne Kontakt": lambda n, e: n.unknown.update({"Kim Neumann": ["a.md", "b.md", "c.md"]}),
    }
    today = "2026-12-31"
    first = look(*world(), {}, today)
    out = [("stimmige Daten ergeben keinen Vorschlag", not first, ", ".join(d["kind"] for d in first))]
    for kind, harm in cases.items():
        n, e = world()
        harm(n, e)
        got = {d["kind"] for d in look(n, e, {}, today)}
        out.append(("fehlerhafter Datensatz wird erkannt: " + kind, kind in got, "gemeldet: " + (", ".join(got) or "nichts")))
    return out
