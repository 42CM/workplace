"""Baut einen Beispiel-Vault mit erfundenen Namen für die Handbuch-Screenshots.
Aufruf: python handbuch_demo.py <zielordner>"""
import datetime as dt, sys
from pathlib import Path

root = Path(sys.argv[1]); today = dt.date.today()
mon = today - dt.timedelta(days=today.weekday())
def w(rel, txt):
    p = root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(txt.strip() + "\n", encoding="utf-8")
D = lambda n: (today + dt.timedelta(days=n)).isoformat()
w("01 Daily Notes/%s.md" % D(-1), f"""---
tags: [daily, digitalisierung, musterstadt]
kontakte: [Anna Weber, Tom Schulz]
---
# {D(-1)} – Gestern · Musterstadt, Förderantrag
## Musterstadt
Abstimmung zur Datenplattform. Anna Weber wünscht eine kurze Entscheidungsvorlage für den Ausschuss.
- [ ] Entscheidungsvorlage Datenplattform skizzieren 📅 {D(3)}
## Förderantrag Landkreis
Tom Schulz schickt die Zahlen bis Freitag.
""")
w("01 Daily Notes/%s.md" % D(-3), f"""---
tags: [daily, strategie]
kontakte: [Lea Kraus]
---
# {D(-3)} – Strategie-Workshop vorbereitet
## Landkreis Beispiel
Workshop-Ablauf mit Lea Kraus abgestimmt.
- [ ] Moderationskarten drucken ⏳ {D(1)}
""")
w("01 Daily Notes/%s.md" % D(-8), f"""---
tags: [daily, netzwerk]
kontakte: [Jonas Berg]
---
# {D(-8)} – Netzwerktreffen
## Netzwerk
Austausch mit Jonas Berg über Smart-City-Förderung.
""")
w("03 Projekte/Stadt Musterstadt/Datenplattform/! Datenplattform.md", f"""---
tags: [projekt, digitalisierung, daten]
status: Beauftragt
kunde: Stadt Musterstadt
kontakte: [Anna Weber]
---
# Datenplattform
## Ziel
Gemeinsame Datenplattform für Verwaltung und Stadtwerke.
- [ ] Entscheidungsvorlage für den Ausschuss abstimmen 📅 {D(3)}
- [ ] Workshop-Protokoll an Anna Weber senden
- [ ] Datenkatalog mit Fachbereichen prüfen ⏳ {D(4)}
""")
w("03 Projekte/Landkreis Beispiel/Strategie 2030/! Strategie 2030.md", f"""---
tags: [projekt, strategie]
status: Angebot
kunde: Landkreis Beispiel
kontakte: [Lea Kraus]
---
# Strategie 2030
- [ ] Angebot kalkulieren 📅 {D(5)}
- [ ] Referenzen zusammenstellen
""")
w("03 Projekte/Landkreis Beispiel/Förderantrag/! Förderantrag.md", f"""---
tags: [projekt, foerdermittel]
status: Gespräch
kunde: Landkreis Beispiel
kontakte: [Tom Schulz]
---
# Förderantrag
- [ ] Zahlen von Tom Schulz einarbeiten ⏳ {D(0)}
""")
w("03 Projekte/Eigene Ideen/Vortrag Datenkultur/! Vortrag Datenkultur.md", """---
tags: [projekt, vortrag, daten]
status: Idee
---
# Vortrag Datenkultur
- [ ] Gliederung entwerfen
""")
w("02 Inbox/Brain Dump.md", f"""# Brain Dump
- {D(0)} 08:40 Idee: Datenkultur-Vortrag mit Beispielen aus Musterstadt
- {D(0)} 09:15 Lea Kraus wegen Raum fragen
""")
w("02 Inbox/Sprachnotizen.md", "# Sprachnotizen\n")
def wd(n):   # n-ter Arbeitstag ab heute (negativ: zurück)
    d, step = today, (1 if n >= 0 else -1)
    for _ in range(abs(n)):
        d += dt.timedelta(days=step)
        while d.weekday() > 4:
            d += dt.timedelta(days=step)
    return d
def ev(day, s, e, t, loc=""):
    d = wd(day).strftime("%Y%m%d")
    return f"BEGIN:VEVENT\nUID:{t}{d}{s}\nDTSTART:{d}T{s}00\nDTEND:{d}T{e}00\nSUMMARY:{t}\nLOCATION:{loc}\nATTENDEE:mailto:a@example.org\nATTENDEE:mailto:b@example.org\nEND:VEVENT\n"
evs = [ev(0, "0900", "0930", "Team-Runde"), ev(0, "1000", "1100", "Musterstadt Datenplattform Abstimmung", "Teams"),
       ev(0, "1400", "1500", "Landkreis Beispiel Förderantrag", "Kreishaus"), ev(1, "0900", "1630", "Strategie-Workshop Landkreis Beispiel", "Kreishaus"),
       ev(1, "1100", "1130", "Kurzgespräch Lea Kraus"), ev(-1, "1000", "1200", "Musterstadt Lenkungskreis", "Rathaus"),
       ev(3, "1300", "1400", "Vorbereitung Strategie 2030 Angebot"), ev(4, "1000", "1100", "Musterstadt Ausschuss Vorgespräch", "Rathaus"),
       ev(6, "0900", "1200", "Workshop Datenkatalog Musterstadt", "Rathaus")]
w("00 Cockpit/calendar.ics", "BEGIN:VCALENDAR\nVERSION:2.0\n" + "".join(evs) + "END:VCALENDAR")
print("ok", root)
