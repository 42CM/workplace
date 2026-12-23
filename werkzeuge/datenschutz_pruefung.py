#!/usr/bin/env python3
"""
Datenschutz-Prüfung vor dem Hochladen.

Sucht in den Dateien des Repositorys nach persönlichen Daten, die nie auf
GitHub landen dürfen: Kalender-Links, E-Mail-Adressen, Benutzerpfade,
private Dateien (config.json, state.json, Profilbild) und Wörter aus einer
eigenen, lokalen Liste (.privat-woerter.txt, steht in .gitignore).

Aufruf:
  python werkzeuge/datenschutz_pruefung.py            prüft alle Dateien im Repository
  python werkzeuge/datenschutz_pruefung.py --staged   prüft nur, was gerade committet wird (Git-Hook)

Ergebnis: Exit-Code 0 = sauber, 1 = Fundstellen (der Commit wird abgebrochen).
Benötigt nur Python 3.9+ und Git.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OWN_FILE = "werkzeuge/datenschutz_pruefung.py"
WORDLIST = ROOT / ".privat-woerter.txt"

# Dateien, die nie ins Repository gehören
FORBIDDEN_NAMES = {"config.json", "state.json", "profilbild.jpg", "firmenlogo.png", "gesicht.png", "gesicht.ico",
                   "UMZUG.txt", ".privat-woerter.txt", "calendar_cache.json", "news.json"}
FORBIDDEN_SUFFIX = (".ics", ".log")
ROOT_ONLY = {"aliases.json"}   # vorlagen/aliases.json ist erlaubt, eine aliases.json im Hauptordner nicht

# Ausdrücklich erlaubte Zeilen (Datei, Erkennungsmerkmal der Zeile). Siehe CLAUDE.md Abschnitt 1:
# die Autorenangabe auf der Über-Seite und die Urheberzeile, beides vom Inhaber freigegeben.
ALLOW_LINES = [("web/cockpit.html", 'if(stTab === "ueber") b = `<div class="about">'),
               # Urheberzeile (Zustimmung des Inhabers 19.12.2026): nur Name, Jahr und Website
               ("NOTICE", "Copyright (c) 2026 Christian Mainka (www.christian-mainka.de)"),
               ("README.md", "Copyright (c) 2026 Christian Mainka (www.christian-mainka.de)"),
               ("CITATION.cff", "  - family-names: Mainka"),
               ("CITATION.cff", "    given-names: Christian"),
               ("CITATION.cff", '    website: "https://www.christian-mainka.de"'),
               (".zenodo.json", '    {"name": "Mainka, Christian"}')]

# Erlaubte Platzhalter
OK_MAIL = re.compile(r"@(example\.(org|com|net|de)|users\.noreply\.github\.com|anthropic\.com)$", re.I)
OK_USER = {"name", "<name>", "public", "default", "%username%", "$env:username", "user", "runner", "ubuntu"}

PATTERNS = [
    ("Outlook-Kalenderlink", re.compile(r"outlook\.(office365|office|live)\.com/owa/calendar/(?!…)[A-Za-z0-9%._-]{8,}", re.I)),
    ("Kalender-Abo-Link", re.compile(r"(webcal|https?)://[^\s\"'<>]+\.ics\?[^\s\"'<>]{10,}", re.I)),
    ("Kalender-Abo-Link", re.compile(r"webcals?://(?!<)[^\s\"'<>]{8,}", re.I)),
    ("Kalender-Abo-Link", re.compile(r"https?://(?!<)[^\s\"'<>]+/[^\s\"'<>/]{12,}\.ics\b", re.I)),
    ("Telefonnummer", re.compile(r"(?<![\w.])(\+49|0049|\(0\d{2,5}\)|0\d{2,5})[ /-]?\d{2,}([ -]?\d{2,}){1,3}(?![\w.])")),
    ("E-Mail-Adresse", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("Benutzerpfad", re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s\"'<>]+)", re.I)),
    ("Benutzerpfad", re.compile(r"(?<![\w.])/(?:Users|home)/([A-Za-z][\w.-]+)")),
    ("OneDrive-Pfad", re.compile(r"OneDrive\s*-\s*[^\\/\s\"']+", re.I)),
    ("Schlüssel oder Token", re.compile(r"(sk-ant-[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|xox[bpas]-[A-Za-z0-9-]{10,})")),
]


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout


def file_list(staged):
    if staged:
        out = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    else:
        out = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return [f for f in out.split("\0") if f]


def read(rel, staged):
    if staged:
        data = subprocess.run(["git", "show", ":" + rel], cwd=ROOT, capture_output=True).stdout
    else:
        data = (ROOT / rel).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="ignore")      # UTF-16 (z. B. aus PowerShell) nicht als Binärdatei übergehen
    if b"\0" in data[:4096]:
        return None   # Binärdatei
    return data.decode("utf-8", errors="ignore")


def private_words():
    if not WORDLIST.exists():
        return []
    words = []
    for line in WORDLIST.read_text(encoding="utf-8-sig").splitlines():
        w = line.strip()
        if w and not w.startswith("#"):
            words.append(w)
    return words


def main():
    staged = "--staged" in sys.argv
    words = private_words()
    word_rx = [(w, re.compile(re.escape(w), re.I)) for w in words]
    hits = []
    files = file_list(staged)
    if not files and not staged:
        print("Datenschutz-Prüfung: keine Dateien gefunden. Läuft das Skript in einem Git-Repository?")
        return 2
    for rel in files:
        name = rel.rsplit("/", 1)[-1]
        if name in FORBIDDEN_NAMES or name.endswith(FORBIDDEN_SUFFIX) or (name in ROOT_ONLY and "/" not in rel):
            hits.append((rel, 0, "Private Datei", name))
            continue
        if rel == OWN_FILE:
            continue
        text = read(rel, staged)
        if text is None:
            continue
        for no, line in enumerate(text.splitlines(), 1):
            if any(rel == f and mark in line for f, mark in ALLOW_LINES):
                continue
            for label, rx in PATTERNS:
                for m in rx.finditer(line):
                    s = m.group(0)
                    if label == "E-Mail-Adresse" and OK_MAIL.search(s):
                        continue
                    if label == "Benutzerpfad" and m.group(1).lower() in OK_USER:
                        continue
                    hits.append((rel, no, label, s))
            for w, rx in word_rx:
                if rx.search(line):
                    hits.append((rel, no, "Wort aus .privat-woerter.txt", w))
    if not hits:
        print("Datenschutz-Prüfung: sauber (%s, %d eigene Wörter)." % ("Commit" if staged else "alle Dateien", len(words)))
        return 0
    print("Datenschutz-Prüfung: %d Fundstelle(n). Bitte entfernen, bevor hochgeladen wird:\n" % len(hits))
    for rel, no, label, s in hits:
        print("  %s%s  %s: %s" % (rel, ":%d" % no if no else "", label, s[:80]))
    print("\nPersönliches gehört in die lokale config.json (%LOCALAPPDATA%\\Workplace), nicht in den Code.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
