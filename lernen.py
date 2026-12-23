"""Workplace lernt: Regeln aus deinen Korrekturen, in Klartext im Vault.

Die Notiz „Workplace lernt.md“ liegt im Cockpit-Ordner (bisheriger Vault: 00 Cockpit, Workplace-Ordner: System).
Du kannst sie in Obsidian lesen, ändern oder Zeilen löschen. Claude liest sie bei jedem Auftrag mit.
Neue Regeln entstehen nur mit deiner Zustimmung: per „Merk dir: …“ beim Diktieren oder Festhalten,
oder wenn du einen Vorschlag „Soll ich mir das merken?“ bestätigst. Vor jeder Änderung liegt eine Kopie im Sicherungsordner.
"""
import datetime as dt
import re
from pathlib import Path

import cockpit as c

NAME = "Workplace lernt.md"
HEAD = ("---\ntyp: system\n---\n\n# Workplace lernt\n\n"
        "Hier steht, was Workplace aus deinen Entscheidungen gelernt hat. Die KI liest diese Notiz bei jedem Auftrag mit.\n"
        "Du kannst Zeilen ändern oder löschen. Neue Regeln: beim Diktieren „Merk dir: …“ sagen.\n\n## Regeln\n")
MERK = re.compile(r"^\s*(?:bitte\s+)?(?:merk(?:e)?\s+dir|merken\s*:|notier\s+dir|lern(?:e)?\s*:)\s*[:,.\-–]?\s*(.+)$", re.I | re.S)


def rel():
    return c.PATHS["cockpit"] + "/" + NAME


def path(vault):
    return Path(vault) / rel()


def merk(text):
    """Gibt die Regel zurück, wenn der Text mit „Merk dir …“ beginnt, sonst ""."""
    m = MERK.match(str(text or ""))
    if not m:
        return ""
    r = re.sub(r"\s+", " ", m.group(1)).strip().rstrip(".")
    return (r[:1].upper() + r[1:])[:400] if len(r) >= 4 else ""


def rules(vault):
    """Regeln als Liste von Texten (ohne Herkunftsvermerk)."""
    p = path(vault)
    if not p.is_file():
        return []
    out, inside = [], False
    for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if line.startswith("## "):
            inside = line.strip().lower() == "## regeln"
            continue
        if inside and re.match(r"^\s*[-*]\s+\S", line) and not re.match(r"^\s*[-*]\s+\[x\]", line, re.I):
            out.append(re.sub(r"\s*_\([^)]*\)_\s*$", "", re.sub(r"^\s*[-*]\s+", "", line)).strip())
    return [r for r in out if r]


def add(vault, rule, quelle):
    """Hängt eine Regel an (legt die Notiz bei Bedarf an). Gleiche Regel wird nicht doppelt eingetragen."""
    vault = Path(vault)
    rule = re.sub(r"\s+", " ", str(rule or "")).strip()
    if len(rule) < 4:
        raise c.Conflict("Die Regel ist zu kurz.")
    if rule.lower() in (r.lower() for r in rules(vault)):
        return False
    p = path(vault)
    line = "- %s _(%s, %s)_" % (rule, quelle, dt.date.today().strftime("%d.%m.%Y"))
    with c._write_lock:
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            c.write_text(p, HEAD + line + "\n", False)
            return True
        raw = p.read_bytes()
        bom = raw.startswith(b"\xef\xbb\xbf")
        content = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
        nl = "\r\n" if "\r\n" in content else "\n"
        c.backup(p, vault)
        if re.search(r"^## Regeln\s*$", content, re.M):
            # ans Ende des Abschnitts „Regeln“, vor dem nächsten Abschnitt
            m = re.search(r"^## Regeln\s*$(.*?)(?=^## |\Z)", content, re.M | re.S)
            body = m.group(1).rstrip()
            content = content[:m.start(1)] + body + nl + line + nl + (nl if content[m.end(1):] else "") + content[m.end(1):].lstrip("\r\n")
        else:
            content = content.rstrip() + nl + nl + "## Regeln" + nl + line + nl
        c.write_text(p, content, bom)
    return True


def prompt_block(vault):
    """Abschnitt für Claude-Aufträge. Leer, solange es keine Regeln gibt."""
    try:
        R = rules(vault)
    except OSError:
        return ""
    if not R:
        return ""
    return ("Gelernte Regeln des Nutzers (aus „%s“, bitte beachten, gehen allgemeinen Gewohnheiten vor):\n%s\n\n"
            % (rel(), "\n".join("- " + r for r in R[:60])))
