"""Probelauf: Was käme aus einem bisherigen Vault in einen Workplace-Ordner (ab 2.0)?

Aufruf: python uebertragung.py <alter Vault> <bericht.md>

Liest den alten Vault nur (Institutionen.md, Projektordner, Daily Notes, Gespräche) und schreibt einen Bericht als
Markdown an die angegebene Stelle. Im Vault wird nichts angelegt oder geändert. Der Bericht zeigt:
  - welche Organisationen, Personen und Projekte in die Datenbank kämen und mit welchen Angaben,
  - wo Namen doppelt oder sehr ähnlich sind (vor der Übernahme klären),
  - Namen, die nur in Notizen vorkommen (Kandidaten, nicht automatisch übernommen),
  - wie viele Daily-Abschnitte schon einem Projekt zugeordnet werden könnten.
Die eigentliche Übertragung kommt erst, wenn der Bericht geprüft und die offenen Fragen entschieden sind.
"""
import datetime as dt
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cockpit as c          # noqa: E402
import daten                 # noqa: E402

PHASE_MAP = {"aktiv": "Beauftragt", "beauftragt": "Beauftragt", "laufend": "Beauftragt", "angebot": "Angebot", "idee": "Idee",
             "gespräch": "Gespräch", "pausiert": "pausiert", "ruht": "pausiert", "abgeschlossen": "abgeschlossen", "erledigt": "abgeschlossen",
             "archiv": "abgeschlossen", "done": "abgeschlossen", "fertig": "abgeschlossen", "active": "Beauftragt", "offen": "Idee"}
STOP = {"stadt", "landkreis", "kreis", "gemeinde", "region", "partner", "intern", "der", "die", "das", "und", "für", "von"}
SAMMEL = re.compile(r"^(eigene|ehrenamt|privat|intern|sonstige|allgemein)|\bintern$", re.I)


def tokens(name):
    return {t for t in re.findall(r"[a-zäöüß0-9]+", name.lower()) if t not in STOP and len(t) > 1}
ART_MAP = {"kommune": "kunde", "kreis": "kunde", "land": "kunde", "bund": "kunde", "kunde": "kunde", "partner": "partner",
           "netzwerk": "netzwerk", "verband": "netzwerk", "intern": "intern", "firma": "intern", "unternehmen": "kontakt"}
NAME_RE = re.compile(r"\b([A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)?)\s+([A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)?)\b")


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    vault, out = Path(argv[0]), Path(argv[1])
    if not vault.is_dir():
        print("Vault nicht gefunden:", vault)
        return 2
    if c.inside(vault, out):
        print("Der Bericht darf nicht in den Vault (der Probelauf schreibt dort nichts).")
        return 2
    today = dt.date.today()
    c.PATHS.update(c.DEFAULT_PATHS if hasattr(c, "DEFAULT_PATHS") else {})
    insts = c.load_institutions(vault)
    projects = c.load_projects(vault, today)
    L = []
    w = L.append

    # ---------------------------------------------------------------- Organisationen
    orgs = {}
    for k, i in insts["inst"].items():
        nm = i["name"] or k
        orgs[nm] = {"name": nm, "kurz": k, "art": ART_MAP.get(i["typ"], "kontakt"), "quelle": "Institutionen.md", "typ_alt": i["typ"]}
    by_kurz = {o["kurz"]: o["name"] for o in orgs.values()}
    folder_map = {}
    for p in projects:
        k = p.get("kunde")
        if not k or k in folder_map:
            continue
        hit = next((o for o in orgs.values() if k.lower() in (o["name"].lower(), o["kurz"].lower())), None)
        if not hit and tokens(k):
            hit = next((o for o in orgs.values() if tokens(o["name"]) and (tokens(k) <= tokens(o["name"]) or tokens(o["name"]) <= tokens(k))), None)
        if hit:
            folder_map[k] = hit["name"]
            continue
        folder_map[k] = k
        orgs[k] = {"name": k, "kurz": "", "art": "kunde", "quelle": "Projektordner" + (" (Sammelordner?)" if SAMMEL.search(k) else ""), "typ_alt": ""}

    # ---------------------------------------------------------------- Personen
    persons = {}
    for n, pinfo in insts["people"].items():
        persons[n] = {"name": n, "org": by_kurz.get(pinfo.get("k") or "", ""), "funktion": pinfo.get("funktion") or "",
                      "quelle": "Institutionen.md", "projekte": set()}
    cand = defaultdict(set)
    for p in projects:
        for n in p.get("kontakte") or []:
            n = daten.link_target(n) if hasattr(daten, "link_target") else n
            if n in persons:
                persons[n]["projekte"].add(p["name"])
            else:
                cand[n].add("Projekt-Kopf „%s“" % p["name"])

    # ---------------------------------------------------------------- Projekte
    prj = []
    for p in projects:
        st = str(p.get("status") or "").strip()
        phase = PHASE_MAP.get(st.lower(), "")
        prj.append({"name": p["name"], "kunde": folder_map.get(p.get("kunde") or "", p.get("kunde") or ""), "ordner": p.get("kunde") or "", "status": st, "phase": phase or "Idee",
                    "unklar": not phase, "pfad": p.get("path", ""), "kontakte": p.get("kontakte") or []})

    # ---------------------------------------------------------------- Daily Notes
    droot = vault / c.PATHS["daily"]
    dailies = sorted(droot.rglob("*.md")) if droot.is_dir() else []
    pnames = {x["name"].lower(): x["name"] for x in prj}
    secs, secs_proj, name_hits = 0, 0, Counter()
    known = {n.lower() for n in persons}
    for f in dailies:
        text = c.read(f) or ""
        for line in text.splitlines():
            if line.startswith("## "):
                secs += 1
                h = line[3:].lower()
                if any(pn in h for pn in pnames):
                    secs_proj += 1
            for m in NAME_RE.finditer(line):
                nm = "%s %s" % (m.group(1), m.group(2))
                if nm.lower() not in known:
                    name_hits[nm] += 1
    for nm, cnt in name_hits.most_common(400):
        if cnt >= 2:
            cand[nm].add("%d× in Daily Notes" % cnt)

    # ---------------------------------------------------------------- Ähnliche Namen
    sim = []
    pl = sorted(persons)
    for a in range(len(pl)):
        for b in range(a + 1, len(pl)):
            if daten._similar(pl[a], pl[b]):
                sim.append((pl[a], pl[b]))
    ol = sorted(orgs)
    for a in range(len(ol)):
        for b in range(a + 1, len(ol)):
            if daten._similar(ol[a], ol[b]):
                sim.append((ol[a], ol[b]))
    dup_names = [n for n, k in Counter([x.lower() for x in list(orgs) + list(persons) + [p["name"] for p in prj]]).items() if k > 1]
    dup_names = ["%s (als %s)" % (n, ", ".join(t for t, L in (("Organisation", orgs), ("Person", persons), ("Projekt", [p["name"] for p in prj]))
                                              if any(x.lower() == n for x in L))) for n in dup_names]

    # ---------------------------------------------------------------- Bericht
    w("# Probelauf Übertragung in den Workplace")
    w("")
    w("Stand %s. Gelesen aus: `%s`. Im Vault wurde nichts geändert." % (dt.datetime.now().strftime("%d.%m.%Y %H:%M"), vault.name))
    w("")
    w("## Zusammenfassung")
    w("")
    w("- Organisationen: %d (davon %d nur aus Projektordnern)" % (len(orgs), sum(1 for o in orgs.values() if o["quelle"] == "Projektordner")))
    w("- Personen mit Zuordnung (Institutionen.md): %d" % len(persons))
    w("- Projekte: %d (Phase unklar bei %d)" % (len(prj), sum(1 for p in prj if p["unklar"])))
    w("- Daily Notes: %d mit %d Abschnitten, davon %d mit erkennbarem Projekt in der Überschrift" % (len(dailies), secs, secs_proj))
    w("- Namen nur in Notizen (Kandidaten, werden NICHT automatisch übernommen): %d" % len(cand))
    w("- Doppelte Namen über Typen hinweg: %d, sehr ähnliche Namen: %d" % (len(dup_names), len(sim)))
    w("")
    w("## Zu entscheiden vor der Übertragung")
    w("")
    if dup_names:
        w("**Gleicher Name für verschiedene Dinge** (in der Datenbank müssen Namen eindeutig sein):")
        w("")
        for n in dup_names:
            w("- %s" % n)
        w("")
    if sim:
        w("**Sehr ähnliche Namen** (dieselbe Person/Organisation? Dann einen als weiteren Namen eintragen):")
        w("")
        for a, b in sim:
            w("- %s / %s" % (a, b))
        w("")
    sam = [o for o in orgs.values() if "Sammelordner" in o["quelle"]]
    if sam:
        w("**Ordner, die eher Sammelordner als Organisationen sind** (Vorschlag: Projekte der eigenen Firma zuordnen):")
        w("")
        for o in sam:
            w("- %s" % o["name"])
        w("")
    mapped = sorted((k, v) for k, v in folder_map.items() if k != v)
    if mapped:
        w("**Kundenordner, die einer Organisation aus Institutionen.md zugeordnet wurden** (bitte prüfen):")
        w("")
        for k, v in mapped:
            w("- Ordner „%s“ → %s" % (k, v))
        w("")
    unk = [p for p in prj if p["unklar"]]
    if unk:
        w("**Projekte mit unklarer Phase** (Vorschlag: Idee):")
        w("")
        for p in unk:
            w("- %s (Status bisher: „%s“)" % (p["name"], p["status"] or "leer"))
        w("")
    w("## Organisationen")
    w("")
    w("| Name | Kürzel | Beziehung (Vorschlag) | Art bisher | Quelle |")
    w("|---|---|---|---|---|")
    for o in sorted(orgs.values(), key=lambda x: x["name"].lower()):
        w("| %s | %s | %s | %s | %s |" % (o["name"], o["kurz"], o["art"], o["typ_alt"], o["quelle"]))
    w("")
    w("## Personen")
    w("")
    w("| Name | Organisation | Funktion | Projekte |")
    w("|---|---|---|---|")
    for p in sorted(persons.values(), key=lambda x: x["name"].lower()):
        w("| %s | %s | %s | %s |" % (p["name"], p["org"] or "–", p["funktion"], ", ".join(sorted(p["projekte"]))))
    w("")
    w("## Projekte")
    w("")
    w("| Projekt | Kunde | Phase (Vorschlag) | Status bisher | Kontakte im Kopf |")
    w("|---|---|---|---|---|")
    for p in sorted(prj, key=lambda x: (x["kunde"].lower(), x["name"].lower())):
        w("| %s | %s | %s | %s | %s |" % (p["name"], p["kunde"] or "–", p["phase"], p["status"], ", ".join(p["kontakte"][:6])))
    w("")
    w("## Kandidaten aus Notizen (nicht übernommen)")
    w("")
    w("Diese Namen stehen in Projektköpfen oder mehrfach in Daily Notes, aber nicht in Institutionen.md. Die Liste ist eine Suche nach")
    w("„Vorname Nachname“ und enthält auch Fehltreffer (Orte, Produkte). Wer davon eine echte Person ist, entscheidest du.")
    w("")
    for n, src in sorted(cand.items(), key=lambda x: x[0].lower())[:300]:
        w("- %s: %s" % (n, ", ".join(sorted(src))))
    w("")
    w("## Was die echte Übertragung tun würde")
    w("")
    w("1. Neuen Workplace-Ordner anlegen (der alte Vault bleibt unverändert als Archiv).")
    w("2. Organisationen, Personen und Projekte aus den Tabellen oben in die Datenbank schreiben (nach deinen Entscheidungen).")
    w("3. Projektordner mit Notizen, Gesprächen, Dokumenten kopieren, Projektkopf aus der Datenbank.")
    w("4. Daily Notes kopieren; Abschnitte mit erkennbarem Projekt bekommen `## [[Projekt]]`, der Rest bleibt wie er ist und erscheint in der Datenprüfung.")
    w("5. Namen in Notizen werden nicht automatisch verlinkt. Die Datenprüfung schlägt Verweise vor, du bestätigst sie.")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("Bericht:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
