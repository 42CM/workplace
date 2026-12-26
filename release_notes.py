"""Neuerungen nach einem Update: liest die Abschnitte „## Neu in X“ aus LIESMICH.md.

Dieselbe Datei speist das Fenster nach dem Update, die Seite „Neuigkeiten“ der Website und die Beschreibung des
Release auf GitHub. Ein Text genügt also für alle drei Stellen."""
import re

HEAD = re.compile(r"^## Neu in (\d+(?:\.\d+)*)\s*(?::\s*(.*))?$")


def parse(text):
    """Text von LIESMICH.md -> [{"version", "intro": [Absätze], "items": [Punkte]}], neueste Fassung zuerst."""
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            cur = {"version": m.group(1), "intro": [m.group(2)] if m.group(2) else [], "items": []}
            out.append(cur)
        elif re.match(r"^##? ", line):
            cur = None
        elif cur is not None and line.strip():
            item = re.match(r"^\s*[-*] (.+)$", line)
            if item:
                cur["items"].append(item.group(1).strip())
            else:
                cur["intro"].append(line.strip())
    return out


def between(sections, key, since, upto):
    """Alle Fassungen nach `since` bis einschließlich `upto`. Ohne `since` nur `upto` selbst. `key` macht Nummern vergleichbar."""
    if not since:
        return [s for s in sections if key(s["version"]) == key(upto)]
    return [s for s in sections if key(since) < key(s["version"]) <= key(upto)]
