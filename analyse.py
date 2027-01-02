"""
Analyse: Wissensnetz (Graph aus Links, Tags, Personen) und Radar (Themen und Akteure im Zeitverlauf,
Auffälligkeiten). Liest nur, schreibt nie. Ergebnis wird zwischengespeichert, bis sich eine Notiz ändert.
"""
import datetime as dt
import os
import re
import threading
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

import bilanz
import cockpit as c
import kern as K
import project_plan
import project_status

SKIP_DIRS = {".obsidian", ".trash", ".git", ".agents", "node_modules"}
LINK_RE = re.compile(r"\[\[([^\]|#^]+)(?:[#^][^\]|]*)?(?:\|[^\]]*)?\]\]")
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
OK_RE = re.compile(r"^\s*[-*+] \[[xX]\]\s+(.+?)\s*✅\s*(\d{4}-\d{2}-\d{2})", re.M)
_cache = {"key": None, "data": None}
_lock = threading.Lock()


def _scan(vault: Path):
    """Alle Notizen, robust gegen gesperrte oder kaputte Ordner (OneDrive, Links, Zugriffsfehler)."""
    files = []
    for root, dirs, names in os.walk(vault, onerror=lambda e: None):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        for nm in names:
            if not nm.lower().endswith(".md"):
                continue
            p = Path(root) / nm
            try:
                files.append((p, p.relative_to(vault).as_posix(), p.stat().st_mtime))
            except OSError:
                pass
    return files


def _norm_tag(t):
    return t.strip().strip("#").lower()


def _kind(rel, title):
    P = c.PATHS
    if rel.startswith(P["daily"] + "/"):
        return "daily"
    if rel.startswith(P["projects"] + "/"):
        if title.startswith("!"):
            return "projekt"
        if "/Gespräche/" in rel:
            return "gespraech"
        return "notiz"
    if rel.startswith(P["cockpit"] + "/"):
        return "cockpit"
    return "notiz"


def _kunde(rel):
    P = c.PATHS
    if not rel.startswith(P["projects"] + "/"):
        return ""
    parts = rel.split("/")
    if len(parts) < 3:
        return ""
    k = parts[1]
    return "" if k.lower() in c.NO_CLIENT_FOLDERS else c.ordner_kunde(k)


def _docs(vault, rel):
    """Dateien im Ordner Dokumente/ neben der Projektnotiz (für „Projekt ohne Dokument“)."""
    if not rel:
        return 0
    d = Path(vault) / Path(rel).parent / "Dokumente"
    try:
        return sum(1 for f in d.rglob("*") if f.is_file() and not f.name.startswith((".", "~$"))) if d.is_dir() else 0
    except OSError:
        return 0


def _kern(vault):
    """Workplace-Datenbank (ab 2.0): Projekte, Personen, Organisationen für Radar und Linsen. Nur lesen."""
    if not (c.WORKPLACE and K.exists(vault)):
        return None
    try:
        with K.Kern(vault) as k:
            org = {r["id"]: r for r in k.rows("organisation")}
            per = {r["id"]: r for r in k.rows("person")}
            prj = k.rows("projekt")
            plans = project_plan.overview(k)
            rol = defaultdict(dict)
            for r in k.db.execute("SELECT projekt_id, person_id, role FROM team_member WHERE role <> '' AND " + K.MEMBER):
                if r["person_id"] in per:
                    rol[r["projekt_id"]][per[r["person_id"]]["name"]] = r["role"]
            return {"orgs": [{"name": o["name"], "art": o["art"], "nr": K.nr_label("organisation", o), "alias": k.aliases(o["id"]), "region": o["region"] or "",
                              "ort": o["ort"] or "", "kurz": o["kurz"] or ""} for o in org.values() if not o["geloescht"]],
                    "people": [{"name": p["name"], "org": (org.get(p["organisation_id"]) or {}).get("name", ""),
                                "orgs": [n for n in [(org.get(p["organisation_id"]) or {}).get("name", "")] + [x[1] for x in k.weitere(p["id"])] if n], "funktion": p["funktion"],
                                "status": p["status"], "nr": K.nr_label("person", p), "alias": k.aliases(p["id"])} for p in per.values()],
                    "projects": [{"name": r["name"], "kunde": (org.get(r["kunde_id"]) or {}).get("name", ""), "phase": project_status.label(r),
                                  "path": r["notiz_pfad"] or "", "nr": K.nr_label("projekt", r), "alias": k.aliases(r["id"]),
                                  "plan": plans.get(r["name"]), "team": [per[x]["name"] for x in k.beteiligte(r["id"]) if x in per], "roles": rol.get(r["id"], {}),
                                  "docs": _docs(vault, r["notiz_pfad"] or "")} for r in prj if not r["geloescht"]]}
    except Exception as ex:      # Analyse darf an der Datenbank nie scheitern
        print("Analyse: Datenbank nicht lesbar:", ex)
        return None


def build(vault: Path, cfg, stand=0):
    """stand: Zähler der Änderungen. In der Datenbank kann sich etwas ändern, ohne dass eine Notiz jünger wird."""
    files = _scan(vault)
    key = (str(vault), stand, len(files), round(max((m for _, _, m in files), default=0), 2), tuple(sorted(c.PATHS.items())))
    with _lock:
        alt = _cache["data"] if _cache["key"] == key else None
    if alt:      # Notizen unverändert: nur Dokumente und Tageswechsel der Arbeitsbilanz nachziehen
        return dict(alt, bilanz=_bilanz(vault, alt["notes"], cfg))
    begun = time.time()      # ab hier wird gelesen: was danach gespeichert wurde, kennt diese Auswertung noch nicht
    try:
        insts = c.load_institutions(vault)
    except Exception:
        insts = {"inst": {}, "people": {}}
    me = {n.lower() for n in (cfg.get("self_names") or [])}
    kd = _kern(vault)
    people = {n for n in insts.get("people", {}) if n.lower() not in me and len(n) > 3}
    hubs_db = {}
    if kd:
        people |= {p["name"] for p in kd["people"] if p["name"].lower() not in me}
        hubs_db = {p["path"]: p["name"] for p in kd["projects"] if p["path"]}
    plow = [(n, n.lower()) for n in people]
    heute, orgn = {}, defaultdict(set)      # ältere Schreibweisen aus der Datenbank: im Text der Notizen stehen sie weiter
    if kd:
        for p in kd["people"]:
            if p["name"] in people:
                plow += [(p["name"], a.lower()) for a in p["alias"] if len(a) > 3]
                heute.update({a.lower(): p["name"] for a in p["alias"]})
        for o in kd["orgs"]:
            orgn[o["name"]] |= {a.lower() for a in o["alias"] if len(a) >= 4}
    palias = {p["name"]: [a.lower() for a in p["alias"] if len(a) >= 6] for p in kd["projects"]} if kd else {}
    notes, by_stem = [], {}
    for p, rel, mt in files:
        text = c.read(p)
        fm, body = c.frontmatter(text)
        title = p.stem
        tags = {_norm_tag(t) for t in c.as_list(fm.get("tags")) if isinstance(t, str)}
        tags |= {_norm_tag(t) for t in c.text_tags(body)}
        tags = {t for t in tags if t and t not in c.CONTROL_TAGS and not t.startswith("status/")}
        kont = {str(x).strip().strip("[]") for x in c.as_list(fm.get("kontakte")) + c.as_list(fm.get("teilnehmer")) + c.as_list(fm.get("personen")) if str(x).strip()}
        kont = {heute.get(x.lower(), x) for x in kont}
        bl = body.lower()
        kont |= {n for n, nl in plow if nl in bl}
        kont = {k for k in kont if k.lower() not in me and len(k) > 2}
        dm = DATE_RE.match(title) or DATE_RE.search(str(fm.get("date") or ""))
        date = dm.group(1) if dm else None
        try:
            dt.date.fromisoformat(date or "")
        except ValueError:      # kein „date“ oder ein Tippfehler wie 2026-02-30: die anderen Felder, zuletzt die Änderung der Datei
            date = bilanz.fest(fm, p.stem) or dt.date.fromtimestamp(mt).isoformat()
        kind = _kind(rel, title)
        if rel in hubs_db:      # Projektnotiz laut Datenbank (Workplace-Ordner haben kein „!“ im Namen)
            kind, title = "projekt", hubs_db[rel]
        n = {"id": rel, "t": title.lstrip("! ").strip() or title, "k": kind, "ku": _kunde(rel), "tags": sorted(tags),
             "kont": sorted(kont), "d": date, "links": [l.strip().split("/")[-1] for l in LINK_RE.findall(text)],   # auch Verweise im Frontmatter (projekt, kunde, personen …)
             "status": str(fm.get("status") or "")}
        if str(fm.get("quelle") or "") == "datenbank":
            n["db"] = 1     # Spiegel-Datei: im Netz sichtbar, im Radar nicht mitgezählt
        if bilanz.fest(fm, p.stem):
            n["fd"] = bilanz.fest(fm, p.stem)
        if not c.WORKPLACE:
            ok = [(m.group(2), c.clean_md(c.MARK_RE.sub("", m.group(1)))) for m in OK_RE.finditer(text) if c.valid_iso(m.group(2))]
            if ok:
                n["ok"] = ok
        if kind == "daily":
            n["_txt"] = body.lower()
        notes.append(n)
        by_stem.setdefault(title.lower(), rel)
        by_stem.setdefault(p.stem.lower(), rel)                       # Link auf den Dateinamen „! Name“
        by_stem.setdefault(p.stem.lstrip("! ").strip().lower(), rel)  # Link auf den Projektnamen ohne „!“
        for a in palias.get(title, []) if rel in hubs_db else []:
            by_stem.setdefault(a, rel)
    # Kanten
    edges = Counter()
    for n in notes:
        for l in n["links"]:
            tgt = by_stem.get(l.lower().removesuffix(".md"))
            if tgt and tgt != n["id"]:
                edges[tuple(sorted((n["id"], tgt)))] += 1
    data = {"notes": notes, "edges": [[a, b, w] for (a, b), w in edges.items()], "people": sorted(people),
            "kunden": sorted({n["ku"] for n in notes if n["ku"]}), "built": dt.datetime.now().isoformat(timespec="seconds"), "begun": begun, "kern": kd}
    # Daily Notes: Kunden und Projekte über Links und Erwähnung im Text zuordnen
    hubs = {n["id"]: n for n in notes if n["k"] == "projekt"}
    kshort = {k: re.sub(r"\s*\(.*?\)", "", k).strip().lower() for k in data["kunden"]}
    for n in notes:
        if n["k"] != "daily":
            continue
        txt, pj, ku = n.pop("_txt", ""), set(), set()
        for l in n["links"]:
            tgt = by_stem.get(l.lower().removesuffix(".md"))
            if tgt in hubs:
                pj.add(hubs[tgt]["t"])
                if hubs[tgt]["ku"]:
                    ku.add(hubs[tgt]["ku"])
        for k, sh in kshort.items():
            if any(len(x) >= 4 and re.search(r"\b" + re.escape(x) + r"\b", txt) for x in {sh} | orgn.get(k, set())):
                ku.add(k)
        for h in hubs.values():
            if any(len(x) >= 6 and x in txt for x in [h["t"].lower()] + palias.get(h["t"], [])):
                pj.add(h["t"])
        n["pj"], n["kus"] = sorted(pj), sorted(ku)
    for n in notes:
        n.pop("links", None)
        n.pop("_txt", None)
    # Schlagworte, die nur einen Kunden, eine andere Organisation oder einen Menschen nennen, sind kein Thema. An der Notiz bleiben sie stehen
    data["name_tags"] = sorted(K.name_tags({t for n in notes for t in n["tags"]}, (kd["orgs"] if kd else []) + [{"name": k} for k in data["kunden"]], people))
    data["radar"] = radar(notes, insts, dt.date.today(), set(data["name_tags"]))
    data["bilanz"] = _bilanz(vault, notes, cfg)
    with _lock:
        _cache.update(key=key, data=data)
    return data


def _bilanz(vault, notes, cfg):
    try:
        return bilanz.build(vault, notes, cfg)
    except Exception as ex:      # Radar und Wissensnetz sollen daran nie scheitern
        traceback.print_exc()
        return {"error": "Insight ließ sich nicht berechnen: %s" % ex}


def _months(today, n=12):
    out, y, m = [], today.year, today.month
    for _ in range(n):
        out.append("%04d-%02d" % (y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def client_year(data, name):
    """Mentions of a client per month, oldest first, from a finished analysis. Same matching of names as rxKuIt in web/cockpit.html."""
    norm = lambda s: re.sub(r"[^a-zäöüß0-9]+", " ", re.sub(r"\s*\(.*?\)", "", str(s or "").lower())).strip()
    n = norm(name)
    for x in ((data or {}).get("radar") or {}).get("items") or []:
        if x["typ"] == "kunde":
            m = norm(x["name"])
            if m == n or len(n) > 5 and (n in m or m in n):
                return x["m"]
    return []


def radar(notes, insts, today, name_tags=frozenset()):
    """Themen (Tags ohne name_tags), Personen, Kunden und Projekte: wie oft, wie zuletzt, Trend, mit wem zusammen."""
    months = _months(today)
    t0 = (today - dt.timedelta(days=365)).isoformat()
    ent = defaultdict(lambda: {"m": Counter(), "last": "", "n": 0, "all": 0, "with": Counter(), "ku": Counter(), "days": []})
    proj_names = {}
    for n in notes:
        if n["k"] == "projekt":
            proj_names[n["id"]] = n["t"]
    for n in notes:
        # Projektnotizen selbst zählen nicht: sie werden beim Abgleich mit der Datenbank oft neu geschrieben und wirkten sonst immer frisch
        if n["d"] < t0 or n["k"] in ("cockpit", "projekt") or n.get("db"):
            continue
        keys = [("thema", t) for t in n["tags"] if t not in name_tags] + [("person", p) for p in n["kont"]]
        if n["ku"]:
            keys.append(("kunde", n["ku"]))
        # Projekt: Hub-Notiz oder Notizen im selben Projektordner
        pdir = "/".join(n["id"].split("/")[:3]) if n["ku"] or n["id"].startswith(c.PATHS["projects"] + "/") else ""
        for pid, pname in proj_names.items():
            if pdir and pid.startswith(pdir + "/"):
                keys.append(("projekt", pname))
                break
        keys += [("kunde", k) for k in n.get("kus", [])] + [("projekt", p) for p in n.get("pj", [])]
        keys = list(dict.fromkeys(keys))
        for k in keys:
            e = ent[k]
            e["all"] += 1
            for kk in ([n["ku"]] if n["ku"] else []) + n.get("kus", []):
                e["ku"][kk] += 1
            for k2 in keys:
                if k2 != k:
                    e["with"]["%s:%s" % k2] += 1
            if not n.get("fd"):     # ohne festes Datum: Wer oder was zusammengehört, zählt. Wann es war, ist unbekannt, Kopieren ändert das Datum der Datei
                continue
            e["m"][n["d"][:7]] += 1
            e["n"] += 1
            e["days"].append(n["d"])
            e["last"] = max(e["last"], n["d"])
    d30 = (today - dt.timedelta(days=30)).isoformat()
    d180 = (today - dt.timedelta(days=180)).isoformat()
    out = []
    for (typ, name), e in ent.items():
        if not e["n"] or e["all"] < 2:      # eine Notiz mit Datum genügt, wenn weitere ohne Datum dazukommen
            continue
        recent = sum(1 for d in e["days"] if d >= d30)
        before = sum(1 for d in e["days"] if d180 <= d < d30) / 5.0
        trend = "neu" if before == 0 and recent >= 2 else "steigt" if recent >= max(2, before * 1.8) else \
            "sinkt" if before >= 1.5 and recent <= before * 0.4 else "stabil"
        age = (today - dt.date.fromisoformat(e["last"])).days if e["last"] else 999
        if age > 60 and e["n"] >= 4:
            trend = "still"
        out.append({"typ": typ, "name": name, "n": e["n"], "r": recent, "last": e["last"], "age": age, "trend": trend,
                    "m": [e["m"].get(m, 0) for m in months], "with": e["with"].most_common(12),
                    "ku": [k for k, _ in e["ku"].most_common(6)]})
    out.sort(key=lambda x: -x["n"])
    return {"months": months, "items": out, "insights": insights(out, notes, today)}


def insights(items, notes, today):
    """Das, was man im Alltag leicht übersieht."""
    I = []
    by = defaultdict(list)
    for x in items:
        by[x["typ"]].append(x)
    still = [x for x in by["person"] + by["kunde"] if x["trend"] == "still"][:6]
    if still:
        I.append({"k": "still", "t": "Ruhig geworden", "s": "Früher oft erwähnt, seit über zwei Monaten nicht mehr. Bewusst so, oder ist der Draht abgerissen?",
                  "items": [{"typ": x["typ"], "name": x["name"], "info": "zuletzt vor %d Tagen, %d× im Jahr" % (x["age"], x["n"])} for x in still]})
    up = [x for x in by["thema"] if x["trend"] in ("steigt", "neu")][:6]
    if up:
        I.append({"k": "up", "t": "Im Kommen", "s": "Themen, die in den letzten 30 Tagen deutlich häufiger auftauchen als im Halbjahr davor.",
                  "items": [{"typ": "thema", "name": x["name"], "info": ("neu, " if x["trend"] == "neu" else "") + "%d× in den letzten 30 Tagen" % x["r"]} for x in up]})
    bridge = sorted([x for x in by["person"] if len(x["ku"]) >= 2], key=lambda x: -len(x["ku"]))[:6]
    if bridge:
        I.append({"k": "bridge", "t": "Brückenpersonen", "s": "Menschen, die bei mehreren Kunden vorkommen. Sie verbinden Welten, oft ohne dass es auffällt.",
                  "items": [{"typ": "person", "name": x["name"], "info": ", ".join(x["ku"][:4])} for x in bridge]})
    cross = sorted([x for x in by["thema"] if len(x["ku"]) >= 3], key=lambda x: -len(x["ku"]))[:6]
    if cross:
        I.append({"k": "cross", "t": "Themen über Kundengrenzen", "s": "Taucht bei drei oder mehr Kunden auf. Kandidat für ein wiederverwendbares Angebot oder einen Austausch zwischen den Kunden.",
                  "items": [{"typ": "thema", "name": x["name"], "info": ", ".join(x["ku"][:4])} for x in cross]})
    blind = [x for x in by["projekt"] if 30 < x["age"] <= 120][:6]
    if blind:
        I.append({"k": "blind", "t": "Aus dem Blick geraten", "s": "Projekte, an denen vor einiger Zeit noch gearbeitet wurde, seit über 30 Tagen aber nichts mehr.",
                  "items": [{"typ": "projekt", "name": x["name"], "info": "zuletzt vor %d Tagen" % x["age"]} for x in blind]})
    single = []
    for k in by["kunde"]:
        ppl = [w for w, _ in k["with"] if w.startswith("person:")]
        if k["n"] >= 6 and len(ppl) == 1:
            single.append({"typ": "kunde", "name": k["name"], "info": "nur " + ppl[0].split(":", 1)[1]})
    if single:
        I.append({"k": "single", "t": "Hängt an einer Person", "s": "Bei diesen Kunden taucht nur ein Ansprechpartner auf. Fällt die Person weg, fehlt der Zugang.",
                  "items": single[:6]})
    d30 = (today - dt.timedelta(days=30)).isoformat()
    share = Counter(k for n in notes if n.get("fd") and n["d"] >= d30 for k in set(([n["ku"]] if n["ku"] else []) + n.get("kus", [])))
    tot = sum(share.values())
    if tot >= 10:
        top, v = share.most_common(1)[0]
        if v / tot >= 0.45:
            I.append({"k": "klumpen", "t": "Schwerpunkt", "s": "Fast die Hälfte deiner Notizen der letzten 30 Tage betrifft einen Kunden. Gewollt, oder kommen andere zu kurz?",
                      "items": [{"typ": "kunde", "name": top, "info": "%d %% der Notizen" % round(100 * v / tot)}]})
    return I
