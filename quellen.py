"""Einstellungen › Quellen und KI: Suchbegriffe pflegen und Adressen prüfen.

Die Quellen selbst stehen in der Datenbank (source_list.py), die Suchbegriffe in Quellen.md. Jede Änderung an der Notiz legt vorher eine
Kopie der ganzen Datei in den Cockpit-Papierkorb (mit Protokoll und Rückgängig). Erklärtexte und alles andere bleiben unangetastet.
"""
import datetime as dt
import re
from pathlib import Path

import cockpit as c
import neu
import tasks_note

TERM_GROUPS = ("Kunden", "Themen", "Region", "Politik", "Ausblenden", "Suche")


def _rel_news():
    return c.NEWS_FILE


def _load(vault: Path, rel):
    p = c.safe_path(vault, rel)
    if not p.exists():
        raise c.Conflict("%s fehlt im Vault" % rel)
    lines, bom = neu._read_lines(p)
    return p, [l[:-1] if l.endswith("\r") else l for l in lines], bom, any(l.endswith("\r") for l in lines)


def _edit(vault: Path, cfg, rel, label, fn, trash=True):
    """fn bekommt die Zeilen (ohne \\r) und gibt die neuen Zeilen zurück. Sichert vorher die ganze Datei
    (trash=False nur für Felder, die die App selbst pflegt und die anderswo mit Rückgängig stehen)."""
    with c._write_lock:
        p, lines, bom, crlf = _load(vault, rel)
        new = fn(list(lines))
        if new == lines:
            return {"changed": False}
        tasks_note.entered(rel, "\n".join(lines), "\n".join(new))      # was in work/place geschrieben wird, ist eine Eingabe
        if not trash:
            c.write_text(p, ("\r\n" if crlf else "\n").join(new), bom)
            return {"changed": True}
        folder = neu._trash_dir(vault, cfg, label)
        f = neu._keep_copy(vault, folder, rel)
        c.write_text(p, ("\r\n" if crlf else "\n").join(new), bom)
        after = neu.file_hash(p)    # Stand nach der Änderung: Rückgängig nur, solange die Datei noch so aussieht
    neu._write_record(folder, {"action": "quellen", "label": label, "when": dt.datetime.now().isoformat(timespec="seconds"),
                               "changes": [], "skipped": [], "copies": [{"file": f, "path": rel}],
                               "restore": [{"file": f, "path": rel, "after": after, "block": neu.block_von(lines, new)}], "undone": None, "error": None})
    return {"changed": True, "trash": folder.name}


def _cell(s):
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "\\|").strip()


# ----------------------------------------------------------------------- Quellen: Adresse prüfen
def source_test(url, art="rss"):
    """Liest eine Quelle einmal probehalber, ohne etwas zu speichern."""
    if not re.match(r"^https?://\S+$", url or ""):
        raise c.Conflict("Adresse fehlt")
    try:
        text, ctype, final = c.http_get(url)
        feed = url
        if not c.is_feed(text, ctype):
            feed = c.discover_feed(final, text)
            if not feed:
                return {"ok": True, "feed": None, "count": 0,
                        "msg": "Webseite erreichbar, aber ohne Feed. Claude prüft sie im Lage-Briefing über die Websuche."}
            text = c.http_get(feed)[0]
        items = c.parse_news_feed(text)
        return {"ok": True, "feed": feed, "count": len(items), "titles": [i["title"] for i in items[:3]],
                "msg": "%d Meldungen gefunden" % len(items) + ("" if feed == url else " (Feed auf der Seite gefunden)")}
    except Exception as ex:
        return {"ok": False, "count": 0, "msg": "Nicht erreichbar: %s" % str(ex)[:140]}


def ev_feed_test(url):
    try:
        text = c.http_get(url.replace("webcal://", "https://", 1))[0]
        items = c.parse_event_feed(text)
        return {"ok": True, "count": len(items), "titles": [i["title"] for i in items[:3]], "msg": "%d Veranstaltungen gefunden" % len(items)}
    except Exception as ex:
        return {"ok": False, "count": 0, "msg": "Nicht erreichbar: %s" % str(ex)[:140]}


# ----------------------------------------------------------------------- Suchbegriffe
def terms(vault: Path):
    t = c.load_news_terms(vault, {})
    return {"kunden": [{"k": k["k"], "name": k["name"], "terms": k["terms"]} for k in t["kunden"]],
            "themen": t["themen"], "region": t["region"], "politik": t["politik"], "ausblenden": t["ausblenden"], "suche": t["suche"]}


def terms_view(vault: Path):
    """Für die Einstellungen: None, wenn die Notiz fehlt (dann bietet die Seite die Vorlage an)."""
    return terms(vault) if c.safe_path(vault, _rel_news()).exists() else None


def _bullets(group, items):
    out = []
    if not isinstance(items, list):
        raise c.Conflict("Suchbegriffe bitte als Liste")
    one = lambda x: re.sub(r"\s+", " ", str(x)).strip()     # Zeilenumbrüche dürfen keine neuen Überschriften erzeugen
    for it in items:
        if not isinstance(it, dict):
            continue
        name = re.sub(r"[*:]", "", one(it.get("name") or it.get("k") or "")).strip()
        terms = it.get("terms") or []
        if isinstance(terms, str):
            terms = terms.split(",")
        ts = ", ".join(one(x) for x in terms if x and one(x))
        if group == "Kunden":
            k = re.sub(r"[*\s]", "", str(it.get("k") or "")).strip()
            if k:
                out.append("- **%s** %s: %s" % (k, name or k, ts))
        elif name:
            out.append("- **%s:** %s" % (name, ts))
    return out


def _terms_apply(lines, data):
    """Ersetzt nur die Spiegelstriche unter ### Kunden/Themen/… im Abschnitt Suchbegriffe."""
    s = next((i for i, l in enumerate(lines) if re.match(r"^##\s+Suchbegriffe\s*$", l.strip())), None)
    if s is None:
        lines += ["", "## Suchbegriffe", ""]
        s = len(lines) - 2
    for g in TERM_GROUPS:
        key = g.lower()
        if key not in data:
            continue
        new = _bullets(g, data[key] or [])
        e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        h = next((i for i in range(s + 1, e) if re.match(r"^###\s+%s" % g, lines[i].strip(), re.I)), None)
        if h is None:
            if not new:
                continue
            ins = e
            while ins > s + 1 and not lines[ins - 1].strip():
                ins -= 1
            lines[ins:ins] = ["", "### " + g] + new
            continue
        j = h + 1
        while j < e and not lines[j].startswith("#") and (lines[j].strip().startswith(("- ", "* ")) or not lines[j].strip()):
            j += 1
        # Leerzeilen am Ende des Blocks behalten
        k = j
        while k > h + 1 and not lines[k - 1].strip():
            k -= 1
        old_b = [x for x in lines[h + 1:k] if re.match(r"^[-*]\s+\*\*", x.strip())]
        keep = [x for x in lines[h + 1:k] if x.strip() and not re.match(r"^[-*]\s+\*\*", x.strip())]
        if old_b == new:
            continue
        lines[h + 1:k] = keep + new
    return lines


def terms_save(vault: Path, cfg, data):
    return _edit(vault, cfg, _rel_news(), "Suchbegriffe geändert", lambda lines: _terms_apply(lines, data))


# ----------------------------------------------------------------------- Institutionen › Personen
def person_set(vault: Path, cfg, name, funktion, kuerzel=""):
    """Trägt die Funktion einer Person in Institutionen.md › Personen ein. Bestehende Zeile: nur eine leere
    Funktion füllen (nichts überschreiben). Fehlt die Person, kommt eine neue Zeile ans Tabellenende."""
    name, funktion, kuerzel = _cell(name), _cell(funktion), _cell(kuerzel)
    if not name or not funktion:
        raise c.Conflict("Bitte Name und Funktion angeben.")
    rel = c.PATHS["cockpit"] + "/Institutionen.md"
    if not (vault / rel).exists():
        raise c.Conflict("Institutionen.md fehlt im Ordner %s." % c.PATHS["cockpit"])
    state = {}

    def fn(lines):
        sec, last, hdr = False, None, None
        for i, l in enumerate(lines):
            s = l.strip()
            if s.startswith("## "):
                if sec:
                    break
                sec = s[3:].strip().lower().startswith("personen")
                continue
            if not sec or not s.startswith("|"):
                continue
            cells = s.strip("|").split("|")
            if hdr is None:
                hdr = i
                continue
            if set(s) <= set("|-: "):
                continue
            last = i
            if cells[0].strip().lower() == name.lower():
                if len(cells) > 2 and cells[2].strip():
                    raise c.Conflict("Für %s steht schon eine Funktion in den Institutionen: %s" % (name, cells[2].strip()))
                parts = l.split("|")             # ['', ' Name ', ' K ', ' Funktion ', ' Rollen ', '']
                while len(parts) < 6:
                    parts.insert(-1, " ")
                w = max(len(parts[3]), len(funktion) + 2)
                parts[3] = (" " + funktion).ljust(w)
                if kuerzel and not parts[2].strip():
                    parts[2] = (" " + kuerzel).ljust(max(len(parts[2]), len(kuerzel) + 2))
                lines[i] = "|".join(parts)
                state["how"] = "ergänzt"
                return lines
        if hdr is None:
            raise c.Conflict("In Institutionen.md gibt es keine Tabelle unter „## Personen“.")
        lines.insert((last if last is not None else hdr + 1) + 1, "| %s | %s | %s |  |" % (name, kuerzel, funktion))
        state["how"] = "neu"
        return lines

    res = _edit(vault, cfg, rel, "Person " + name[:30], fn)
    res["how"] = state.get("how")
    return res
