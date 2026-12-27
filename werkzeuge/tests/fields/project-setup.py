"""Vorlagen für project-4.js und project-5.js: ein Vault im alten Aufbau („alt“) und ein leerer Workplace-Ordner („null“).

    python werkzeuge/tests/fields/project-setup.py <ordner>
    python werkzeuge/tests/teststand.py <arbeitsordner> --port 8801 --vorlage <ordner>/alt
"""
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
FOLDERS = {"alt": ("00 Cockpit", "01 Daily Notes", "02 Inbox", "03 Projekte/Stadt Musterstadt/Altprojekt/Gespräche", "03 Projekte/Stadt Musterstadt/Altprojekt/Dokumente"),
           "null": ("Organisationen", "Personen", "Projekte", "Termine", "Tage", "Inbox", "System")}
NOTES = {"00 Cockpit/Institutionen.md": """# Institutionen

## Institutionen

| Kürzel | Name | Begriffe |
| --- | --- | --- |
| Stadt Musterstadt | Stadt Musterstadt | Musterstadt |

## Personen

| Name | Institution | Funktion |
| --- | --- | --- |
| Erika Musterfrau | Stadt Musterstadt | Leitung |
""", "03 Projekte/Stadt Musterstadt/Altprojekt/! Altprojekt.md": """---
tags: [projekt, altprojekt]
status: aktiv
date: 2026-11-01
kontakte: [Erika Musterfrau]
---

# Altprojekt

## Pinnwand

- Ziel: Beispielziel

## Aufgaben

- [ ] Erste Aufgabe 📅 2026-12-30

## Logbuch
"""}
for name, folders in FOLDERS.items():
    for f in folders:
        (ROOT / name / "vault" / f).mkdir(parents=True, exist_ok=True)
    (ROOT / name / "data").mkdir(exist_ok=True)
    (ROOT / name / "data" / "config.json").write_text(json.dumps({"vault_name": "Beispiel", "self_names": ["Alex Beispiel"], "app": {"user_name": "Alex Beispiel"}}), encoding="utf-8")
for path, text in NOTES.items():
    (ROOT / "alt" / "vault" / path).write_text(text, encoding="utf-8")
print("Vorlagen liegen in", ROOT)
