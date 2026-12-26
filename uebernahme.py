"""Übernahme eines bisherigen Vaults in den Workplace-Modus (ab 2.0.12), direkt im Vault.

Quelle: 00 Cockpit/Institutionen.md (Organisationen, Personen) und die Projektordner 03 Projekte/<Kunde>/<Projekt>/.
Ergebnis: Datenbank System/kern.db, Spiegel-Dateien in Organisationen/ und Personen/, Projektköpfe mit ID.
Die Ordner 00 Cockpit, 01 Daily Notes, 02 Inbox und 03 Projekte bleiben, wie sie sind; geänderte Projektköpfe
werden vorher in den gewohnten Papierkorb kopiert.

plan(vault, entscheidungen) liest nur und liefert Vorschläge. apply(vault, cfg, plan) schreibt.
Entscheidungen (JSON) können Vorschläge überschreiben:
  {"ordner": {"Musterstadt (Landeshauptstadt)": "Landeshauptstadt Musterstadt"},   Kundenordner → Organisation
   "art": {"Firma Muster": "partner"},                                       Beziehung einer Organisation
   "projektname": {"Netzwerk Beispiel": "Netzwerk Beispiel Beratung"},
   "phase": {"Projekt X": "Angebot"}}
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import cockpit as c
import daten
import kern as K

PHASE_MAP = {"aktiv": "In Arbeit", "beauftragt": "Beauftragt", "laufend": "In Arbeit", "in arbeit": "In Arbeit", "angebot": "Angebot", "idee": "Idee",
             "gespräch": "Gespräch", "pausiert": "Pausiert", "ruht": "Pausiert", "abgenommen": "Abgenommen", "abgeschlossen": "Abgeschlossen",
             "erledigt": "Abgeschlossen", "archiv": "Abgeschlossen", "done": "Abgeschlossen", "fertig": "Abgeschlossen",
             "active": "In Arbeit", "offen": "Idee", "gelegentlich": "Beauftragt"}
# Typ in Institutionen.md → Beziehung in der Datenbank
ART_MAP = {"kommune": "kunde", "kreis": "kunde", "land": "kunde", "bund": "kunde", "kunde": "kunde", "partner": "partner",
           "netzwerk": "netzwerk", "verband": "netzwerk", "firma": "partner", "unternehmen": "partner", "team": "intern",
           "intern": "intern", "forschung": "kontakt", "sonstige": "kontakt"}
SAMMEL = re.compile(r"^(eigene|ehrenamt|privat|sonstige|allgemein)", re.I)
INTERN = re.compile(r"\bintern\b", re.I)
ARTWORT = ("Landeshauptstadt", "Landkreis", "Stadt", "Gemeinde", "Region", "Kreis", "Samtgemeinde", "Hansestadt")


def _fold(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().casefold()


def _tokens(s):
    stop = {"stadt", "landkreis", "kreis", "gemeinde", "region", "partner", "intern", "der", "die", "das", "und", "für", "von", "landeshauptstadt"}
    return {t for t in re.findall(r"[a-zäöüß0-9]+", str(s).lower()) if t not in stop and len(t) > 1}


def _folder_names(folder):
    """„Musterstadt (Stadt)“ → [„Stadt Musterstadt“, „Musterstadt“]; „Beispiel (Landkreis)“ → [„Landkreis Beispiel“, …]."""
    m = re.match(r"^(.+?)\s*\(([^)]+)\)\s*$", folder)
    if not m:
        return [folder]
    name, art = m.group(1).strip(), m.group(2).strip()
    out = []
    for a in ARTWORT:
        if art.lower() == a.lower():
            out.append("%s %s" % (a, name))
    return out + [name, "%s (%s)" % (name, art)]


def plan(vault: Path, ent=None):
    ent = ent or {}
    vault = Path(vault)
    today = dt.date.today()
    keep = dict(c.PATHS)
    c.PATHS.update(c.DEFAULT_PATHS)
    try:
        insts = c.load_institutions(vault)
        projects = [p for p in c.load_projects(vault, today)]
    finally:
        c.PATHS.update(keep)
    orgs, warn = {}, []
    for k, i in insts["inst"].items():
        nm = re.sub(r"\s+", " ", (i["name"] or k)).strip()
        if _fold(nm) in {_fold(x) for x in orgs}:
            warn.append("Organisation doppelt in Institutionen.md: %s" % nm)
            continue
        orgs[nm] = {"name": nm, "kurz": k, "art": ART_MAP.get(i["typ"], "kontakt"), "alias": [], "quelle": "Institutionen.md (%s)" % (i["typ"] or "ohne Typ")}
    by_kurz = {o["kurz"]: o["name"] for o in orgs.values()}

    # ---------- Kundenordner → Organisation
    folders = sorted({p["kunde"] for p in projects if p.get("kunde")})
    fmap, how = {}, {}
    for f in folders:
        cands = _folder_names(f)
        hit = None
        if f in (ent.get("ordner") or {}):
            hit = ent["ordner"][f]
            cands = []      # Entscheidung gilt, keine Suche; der Ordnername wird unten trotzdem weiterer Name
        for cnd in cands:      # genauer Name oder Kürzel
            hit = next((o["name"] for o in orgs.values() if _fold(cnd) in (_fold(o["name"]), _fold(o["kurz"]))), None)
            if hit:
                break
        if not hit and cands:
            m = re.search(r"\(([^)]+)\)", f)        # Kürzel in Klammern, z. B. „(NST)“
            if m and m.group(1) in by_kurz:
                hit = by_kurz[m.group(1)]
        if not hit and cands and INTERN.search(f):
            base = INTERN.sub("", f).strip()
            hit = next((o["name"] for o in orgs.values() if _fold(base) == _fold(o["name"])), None)
        if not hit and cands and not SAMMEL.search(f):
            # Wortgleichheit nur, wenn auch die Art passt (sonst würde „Musterstadt (Landeshauptstadt)“ zur Region Musterstadt)
            m = re.match(r"^(.+?)\s*\(([^)]+)\)\s*$", f)
            art = m.group(2).lower() if m else ""
            tk = _tokens(f)
            for o in orgs.values():
                if tk and tk == _tokens(o["name"]) and (not art or art.split()[0] in o["name"].lower()):
                    hit = o["name"]
                    break
        if hit:
            fmap[f], how[f] = hit, "entschieden" if f in (ent.get("ordner") or {}) else "zugeordnet"
        else:
            nm = cands[0]
            fmap[f], how[f] = nm, "neu"
            if nm not in orgs:
                orgs[nm] = {"name": nm, "kurz": "", "art": "intern" if SAMMEL.search(f) or INTERN.search(f) else "kunde", "alias": [],
                            "quelle": "Projektordner" + (" (Sammelordner)" if SAMMEL.search(f) else "")}
        o = orgs.get(fmap[f])
        if o is None:
            orgs[fmap[f]] = o = {"name": fmap[f], "kurz": "", "art": "kunde", "alias": [], "quelle": "Entscheidung"}
        if _fold(f) != _fold(o["name"]) and f not in o["alias"]:
            o["alias"].append(f)        # Ordnername als weiterer Name, damit neue Projekte im selben Ordner landen

    # Zeichen, die in Dateinamen nicht gehen (z. B. „/“), lässt die Datenbank weg. Vorher melden und überall gleich kürzen.
    for nm in list(orgs):
        cl = K.clean(nm, 120)
        if cl != nm:
            warn.append("Name enthält Zeichen, die nicht in Dateinamen passen, wird gespeichert als „%s“: %s (in der App umbenennen)" % (cl, nm))
            o = orgs.pop(nm)
            o["name"] = cl
            orgs[cl] = o
            for f in fmap:
                if fmap[f] == nm:
                    fmap[f] = cl

    # ---------- Projekte
    prj, taken = [], {_fold(x) for x in orgs}
    for p in projects:
        if not p.get("kunde"):
            warn.append("Projekt ohne Kundenordner (liegt direkt in 03 Projekte), nicht übernommen: %s" % p["path"])
            continue
        name = (ent.get("projektname") or {}).get(p["name"], p["name"])
        clash = _fold(name) in taken
        if clash:
            name = "%s (Projekt)" % name
        taken.add(_fold(name))
        st = str(p.get("status") or "").strip()
        ph = (ent.get("phase") or {}).get(p["name"]) or PHASE_MAP.get(st.lower().strip("–- "), "")
        prj.append({"name": name, "ordner_name": p["name"], "kunde": fmap[p["kunde"]], "ordner": p["kunde"], "status_alt": st,
                    "phase": ph or "Beauftragt", "phase_unklar": not ph, "notiz_pfad": p["path"], "kontakte": p.get("kontakte") or [],
                    "umbenannt": clash})
        o = orgs[fmap[p["kunde"]]]
        if o["art"] in ("kontakt", "netzwerk") and o["quelle"].startswith("Institutionen") and not SAMMEL.search(p["kunde"]):
            o.setdefault("hat_projekte", True)

    # ---------- Personen
    persons = {}
    pn = {_fold(x) for x in orgs} | {_fold(x["name"]) for x in prj}
    for n, pinfo in insts["people"].items():
        nm = re.sub(r"\s+", " ", n).strip()
        if _fold(nm) in pn or _fold(nm) in {_fold(x) for x in persons}:
            warn.append("Person nicht übernommen, Name schon vergeben: %s" % nm)
            continue
        persons[nm] = {"name": nm, "organisation": by_kurz.get(pinfo.get("k") or "", ""), "funktion": pinfo.get("funktion") or "", "projekte": [],
                       "quelle": "Institutionen.md"}
    # Kontakte aus Projektköpfen, die noch keine Person sind: vollständige Namen werden Personen.
    # „Frau Musterfrau“ aus Institutionen.md + „Erika Musterfrau“ im Projektkopf → eine Person mit vollem Namen.
    self_names = {_fold(x) for x in (ent.get("ich") or [])}
    seen_k = {}
    for p in prj:
        for k_ in p["kontakte"]:
            nm = re.sub(r"\s+", " ", daten.link_target(k_) if hasattr(daten, "link_target") else k_).strip()
            if _fold(nm) in {_fold(x) for x in persons} or _fold(nm) in self_names or _fold(nm) in pn:
                continue
            if not re.match(r"^(Dr\.\s+)?[A-ZÄÖÜ][\wäöüß.-]+(\s+[A-ZÄÖÜ][\wäöüß-]+)+$", nm) or "(" in nm:
                continue        # nur „Vorname Nachname“, keine Einzelnamen oder Zusätze
            seen_k.setdefault(nm, set()).add(p["kunde"])
    for nm, kunden in sorted(seen_k.items()):
        sur = nm.split()[-1]
        short = next((x for x in persons if re.match(r"^(Frau|Herr)\s+%s$" % re.escape(sur), x)), None)
        if short:
            q = persons.pop(short)
            q.update(name=nm, alias=[short], quelle="Institutionen.md + Projektkopf")
            persons[nm] = q
            continue
        ku = [k_ for k_ in kunden if orgs.get(k_, {}).get("art") != "intern"]
        persons[nm] = {"name": nm, "organisation": ku[0] if len(ku) == 1 and len(kunden) == 1 else "", "funktion": "", "projekte": [],
                       "quelle": "Projektkopf" + (" (mehrere Kunden, Organisation offen)" if len(kunden) > 1 else "")}
    pf = {_fold(x): x for x in persons}
    for p in prj:
        bet = []
        for k_ in p["kontakte"]:
            hit = pf.get(_fold(daten.link_target(k_) if hasattr(daten, "link_target") else k_))
            if hit and hit not in bet:
                bet.append(hit)
                persons[hit]["projekte"].append(p["name"])
        p["beteiligte"] = bet
        p["kontakte_unbekannt"] = [k_ for k_ in p["kontakte"] if _fold(k_) not in pf]

    for nm, a in (ent.get("art") or {}).items():
        if nm in orgs and a in K.ARTEN:
            orgs[nm]["art"] = a
    return {"orgs": sorted(orgs.values(), key=lambda o: o["name"].lower()), "persons": sorted(persons.values(), key=lambda p: p["name"].lower()),
            "projects": sorted(prj, key=lambda p: (p["kunde"].lower(), p["name"].lower())), "folders": [(f, fmap[f], how[f]) for f in folders],
            "warn": warn}


def report(pl, vault_name):
    L = ["---", "typ: bericht", "datum: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "---", "",
         "# Probelauf: Datenbank im Vault", "",
         "Gelesen aus `%s`. Im Vault wurde nichts geändert." % vault_name, "",
         "- Organisationen: %d" % len(pl["orgs"]), "- Personen: %d" % len(pl["persons"]), "- Projekte: %d" % len(pl["projects"]), ""]
    if pl["warn"]:
        L += ["## Hinweise", ""] + ["- " + w for w in pl["warn"]] + [""]
    L += ["## Kundenordner → Organisation", "", "| Ordner | Organisation | Wie |", "|---|---|---|"]
    L += ["| %s | %s | %s |" % x for x in pl["folders"]] + [""]
    L += ["## Organisationen", "", "| Name | Kürzel | Beziehung | weitere Namen | Quelle |", "|---|---|---|---|---|"]
    L += ["| %s | %s | %s | %s | %s |" % (o["name"], o["kurz"], o["art"], ", ".join(o["alias"]), o["quelle"]) for o in pl["orgs"]] + [""]
    L += ["## Projekte", "", "| Projekt | Kunde | Phase | Status bisher | Beteiligte | Kontakte ohne Person |", "|---|---|---|---|---|---|"]
    L += ["| %s%s | %s | %s%s | %s | %s | %s |" % (p["name"], " (umbenannt)" if p["umbenannt"] else "", p["kunde"], p["phase"],
                                                  " (unklar)" if p["phase_unklar"] else "", p["status_alt"], ", ".join(p["beteiligte"]),
                                                  ", ".join(p["kontakte_unbekannt"])) for p in pl["projects"]] + [""]
    L += ["## Personen", "", "| Name | Organisation | Funktion | Projekte | Quelle |", "|---|---|---|---|---|"]
    L += ["| %s%s | %s | %s | %s | %s |" % (p["name"], " (früher „%s“)" % p["alias"][0] if p.get("alias") else "", p["organisation"] or "–", p["funktion"],
                                         ", ".join(p["projekte"]), p.get("quelle", "")) for p in pl["persons"]] + [""]
    return "\n".join(L) + "\n"


def apply(vault: Path, cfg, pl):
    """Schreibt die Datenbank und bindet die Projektnotizen an. Nur, wenn es noch keine Datenbank gibt."""
    vault = Path(vault)
    if K.exists(vault):
        raise c.Conflict("Die Datenbank gibt es schon")
    tmp = K.db_path(vault).with_name("kern.db.aufbau")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    if tmp.exists():
        tmp.unlink()
    err = []
    k = K.Kern(vault, create=True, path=str(tmp))
    try:
        k.quelle = "übernahme"
        for o in pl["orgs"]:
            d = {"name": o["name"], "art": o["art"], "kurz": o["kurz"], "alias": o["alias"]}
            try:
                k.save("organisation", d, None, "Übernahme aus Institutionen.md / Projektordner")
            except K.KernFehler as ex:
                err.append("Organisation %s: %s" % (o["name"], ex))
        for p in pl["persons"]:
            d = {"name": p["name"], "funktion": p["funktion"], "alias": p.get("alias") or []}
            if p["organisation"]:
                d["organisation"] = K.clean(p["organisation"], 120)
            try:
                k.save("person", d, None, "Übernahme aus Institutionen.md")
            except K.KernFehler as ex:
                err.append("Person %s: %s" % (p["name"], ex))
        for p in pl["projects"]:
            d = {"name": p["name"], "kunde": K.clean(p["kunde"], 120), "phase": p["phase"], "notiz_pfad": p["notiz_pfad"],
                 "beteiligte": p["beteiligte"], "erkennung": [p["ordner_name"]],
                 "alias": [p["ordner_name"]] if p["ordner_name"] != p["name"] and not p["umbenannt"] else []}
            try:
                k.save("projekt", d, None, "Übernahme aus %s" % p["notiz_pfad"])
            except K.KernFehler as ex:
                err.append("Projekt %s: %s" % (p["name"], ex))
    except Exception:
        k.close()
        tmp.unlink()
        raise
    k.close()
    import os
    os.replace(str(tmp), str(K.db_path(vault)))
    for d in ("Organisationen", "Personen", "Termine"):
        (vault / d).mkdir(exist_ok=True)
    # ab hier Workplace-Modus mit den Ordnern des Vaults
    c.apply_paths({"paths": c.wp_paths(vault)}, base=c.DEFAULT_PATHS)
    c.WORKPLACE = True
    daten.PROJ, daten.DAILY = c.PATHS["projects"], c.PATHS["daily"]
    import workplace
    with K.Kern(vault) as k2:
        notes = workplace.kern_sync(vault, cfg, k2, "Übernahme in die Datenbank", persist=False)
    return {"fehler": err, "hinweise": notes}


if __name__ == "__main__":
    # python uebernahme.py <vault> <bericht.md> [entscheidungen.json] [--anwenden]
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    vault, out = Path(a[0]), Path(a[1])
    ent = json.loads(Path(a[2]).read_text(encoding="utf-8")) if len(a) > 2 else {}
    pl = plan(vault, ent)
    out.write_text(report(pl, vault.name), encoding="utf-8")
    print("Probelauf:", out, "| Org", len(pl["orgs"]), "Pers", len(pl["persons"]), "Proj", len(pl["projects"]))
    if "--anwenden" in sys.argv:
        cfg = dict(c.DEFAULT_CONFIG, vault_path=str(vault), app={})
        r = apply(vault, cfg, pl)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:4000])
