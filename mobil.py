"""Workplace unterwegs: Status-Datei und Eingang über einen synchronisierten Ordner (z. B. Nextcloud).

Workplace schreibt regelmäßig „Workplace Status.md“ in den gewählten Ordner. Der Cloud-Dienst bringt die Datei aufs Handy.
Diktate und Anweisungen vom Handy landen als Text-Datei im Unterordner „Eingang“. Workplace holt sie ab, trägt sie
in die Daily Note ein und lässt Claude sie einordnen. Abgeholte Dateien wandern nach „Eingang/Übernommen“, gelöscht wird nichts.

Der Ordner liegt außerhalb des Vaults. Der Pfad steht nur in der lokalen config.json (app.mobil_dir).
"""
import datetime as dt
import json
import os
import re
import time
from pathlib import Path

import tasks

STATUS_NAME = "Workplace Status.md"
EINGANG = "Eingang"
DONE = "Übernommen"
TEXT_EXT = (".md", ".txt")
STABLE_S = 45            # Datei so lange unverändert, bevor sie abgeholt wird (Sync und Autospeichern der Handy-App)
MAX_BYTES = 200_000
WT = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WT2 = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
KIND_WORDS = {"praesentation": "Präsentation", "konzept": "Konzept", "brief": "Brief", "protokoll": "Protokoll",
              "angebot": "Angebot", "memo": "Memo"}


def _hm(iso):
    return str(iso or "")[11:16]


def _dm(iso):
    s = str(iso or "")
    return "%s.%s." % (s[8:10], s[5:7]) if len(s) >= 10 else s


def _clean(s, n=110):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = s.replace("[[", "").replace("]]", "")
    s = re.sub(r"\s#[\w-]+", "", s).strip()          # Obsidian-Tags wie #zusage stören auf dem Handy
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _ev_line(e):
    t = "**%s–%s** %s" % (_hm(e.get("start")), _hm(e.get("end")), _clean(e.get("title"), 80))
    extra = [x for x in (_clean(e.get("kunde") or "", 40), _clean(e.get("loc") or "", 40)) if x]
    return t + (" · " + " · ".join(extra) if extra else "")


def status_md(data, ampel, projects, pinned, now, log=(), jobs=()):
    """Reduzierte Übersicht als Markdown. Keine Checkboxen: Änderungen am Handy würden beim nächsten Schreiben verschwinden."""
    data = data or {}
    today = now.date().isoformat()
    tomorrow = (now.date() + dt.timedelta(days=1)).isoformat()
    nowiso = now.isoformat(timespec="minutes")
    L = ["# Workplace · %s, %s" % (WT[now.weekday()], now.strftime("%d.%m.%Y")),
         "", "*Stand %s Uhr. Diese Datei schreibt Workplace neu, Änderungen hier gehen verloren.*", ""]
    L[2] = L[2] % now.strftime("%H:%M")
    L += ["🎙️ **Einsprechen:** Kurzbefehl „Workplace“ auf dem Home-Bildschirm, oder in Nextcloud im Ordner „Eingang“ eine Textdatei anlegen "
          "und diktieren. Auch Anweisungen gehen, z. B. „Aufgabe für Projekt X: …“ oder „Erstelle eine Präsentation für …“.", ""]

    red = [a for a in (ampel or {}).get("red", [])]
    yellow = [a for a in (ampel or {}).get("yellow", [])]
    if red or yellow:
        L.append("## Jetzt wichtig")
        L += ["- 🔴 " + _clean(a.get("text"), 140) for a in red[:4]]
        L += ["- 🟡 " + _clean(a.get("text"), 140) for a in yellow[:5]]
        L.append("")

    evs = sorted(data.get("todays") or [], key=lambda e: e.get("start") or "")
    up = sorted(data.get("upcoming") or [], key=lambda e: e.get("start") or "")
    nxt = next((e for e in evs + up if (e.get("end") or e.get("start") or "") >= nowiso and e.get("kind") != "pause"), None)
    if nxt:
        L += ["## Nächster Termin", ("Heute " if nxt["start"][:10] == today else "%s %s " % (WT2[dt.date.fromisoformat(nxt["start"][:10]).weekday()], _dm(nxt["start"]))) + _ev_line(nxt)]
        pers = [p for p in (nxt.get("persons") or [])][:5]
        if pers:
            L.append("Mit: " + ", ".join(_clean(p, 40) for p in pers))
        if nxt.get("project"):
            L.append("Projekt: " + _clean(nxt["project"], 60))
        L.append("")

    rest = [e for e in evs if (e.get("end") or "") >= nowiso]
    L.append("## Heute")
    L += ["- " + _ev_line(e) for e in rest] if rest else ["- Keine weiteren Termine."]
    L.append("")
    tom = [e for e in up if (e.get("start") or "")[:10] == tomorrow]
    if tom:
        L.append("## Morgen")
        L += ["- " + _ev_line(e) for e in tom[:8]]
        L.append("")

    zs = [z for z in data.get("zusall") or [] if z.get("mine")]
    over = sorted([z for z in zs if tasks.late(z, today)], key=lambda z: z["due"])
    due_today = [z for z in zs if tasks.due_now(z, today)]
    week_end = (now.date() + dt.timedelta(days=7)).isoformat()
    soon = sorted([z for z in zs if z.get("due") and today < z["due"] <= week_end], key=lambda z: z["due"])
    if over or due_today or soon:
        L.append("## Fristen")
        zl = lambda z: "%s%s" % (_clean(z.get("text"), 100), (" (an %s)" % _clean(z.get("person"), 40)) if z.get("person") else "")
        L += ["- 🔴 seit %s: %s" % (_dm(z["due"]), zl(z)) for z in over[:6]]
        L += ["- 🟠 heute: " + zl(z) for z in due_today[:6]]
        L += ["- 🟢 %s %s: %s" % (WT2[dt.date.fromisoformat(z["due"]).weekday()], _dm(z["due"]), zl(z)) for z in soon[:6]]
        L.append("")

    tt = data.get("todayT") or []
    if tt:
        L.append("## Aufgaben heute")
        L += ["- %s%s" % (_clean(t.get("text"), 100), (" · " + _clean(t.get("project"), 40)) if t.get("project") and not str(t["project"]).startswith("Daily") else "")
              for t in tt[:10]]
        if len(tt) > 10:
            L.append("- … und %d weitere" % (len(tt) - 10))
        L.append("")

    focus = focus_projects(projects, pinned, now)
    if focus:
        L.append("## Projekte im Fokus")
        for p in focus:
            bits = [x for x in (_clean(p.get("kunde"), 40), _clean(p.get("status"), 30)) if x]
            if p.get("open"):
                bits.append("%d offen" % p["open"])
            if p.get("next"):
                bits.append("nächster Termin %s %s" % (_dm(p["next"]["start"]), _hm(p["next"]["start"])))
            L.append("- **%s**%s" % (_clean(p.get("title") or p.get("name"), 60), (" · " + " · ".join(bits)) if bits else ""))
        L.append("")

    if jobs or log:
        L.append("## Vom Handy und von der KI")
        L += ["- ⏳ läuft: " + _clean(j, 80) for j in jobs[:4]]
        L += ["- %s %s" % (_hm(x.get("at")) if str(x.get("at", ""))[:10] == today else _dm(x.get("at")) + " " + _hm(x.get("at")), _clean(x.get("text"), 120))
              for x in list(log)[:8]]
        L.append("")
    return "\n".join(L).rstrip() + "\n"


def focus_projects(projects, pinned, now, n=6):
    """Angeheftete Projekte zuerst, dann die mit bald anstehendem Termin, dann die zuletzt bearbeiteten."""
    projects = [p for p in projects or [] if str(p.get("status") or "").lower() not in ("abgeschlossen", "archiv", "erledigt", "pausiert")]
    pin = [p for name in pinned or [] for p in projects if p.get("name") == name]
    horizon = (now.date() + dt.timedelta(days=14)).isoformat()
    soon = sorted([p for p in projects if p.get("next") and p["next"]["start"][:10] <= horizon], key=lambda p: p["next"]["start"])
    recent = sorted(projects, key=lambda p: p.get("mtime") or "", reverse=True)
    out, seen = [], set()
    for p in pin + soon + recent:
        if p["name"] not in seen:
            seen.add(p["name"])
            out.append(p)
        if len(out) >= n:
            break
    return out


def write_status(folder: Path, text: str, min_gap_s=600):
    """Schreibt nur, wenn sich der Inhalt (ohne Stand-Zeile) geändert hat oder die Datei älter als min_gap_s ist.
    So synchronisiert der Cloud-Dienst nicht alle paar Minuten eine unveränderte Datei."""
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / STATUS_NAME
    strip = lambda s: re.sub(r"^\*Stand .*$", "", s, count=1, flags=re.M)
    if p.exists():
        try:
            old = p.read_text(encoding="utf-8")
            if strip(old) == strip(text) and time.time() - p.stat().st_mtime < min_gap_s:
                return False
        except OSError:
            pass
    tmp = folder / (".%s.tmp" % STATUS_NAME)
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)
    return True


def eingang_ready(folder: Path, now_ts=None):
    """Text-Dateien im Eingang, die fertig synchronisiert sind (eine Weile unverändert, nicht leer)."""
    d = folder / EINGANG
    if not d.is_dir():
        return []
    now_ts = now_ts or time.time()
    out = []
    for f in sorted(d.iterdir(), key=lambda x: x.name.lower()):
        n = f.name
        if not f.is_file() or n.startswith((".", "~")) or f.suffix.lower() not in TEXT_EXT or "conflict" in n.lower() or "konflikt" in n.lower():
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        if now_ts - st.st_mtime < STABLE_S or st.st_size == 0 or st.st_size > MAX_BYTES:
            continue
        out.append(f)
    return out


def read_text(f: Path):
    b = f.read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            t = b.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        t = b.decode("utf-8", "replace")
    t = t.replace("\r\n", "\n")
    t = re.sub(r"^#\s*(Neues Dokument|Unbenannt|Untitled|Diktat)\s*\n", "", t.lstrip(), flags=re.I)   # Titelzeile der Handy-App
    return t.strip()


def move_done(f: Path):
    """Nach „Eingang/Übernommen“ verschieben (nie löschen). Freien Namen wählen."""
    d = f.parent / DONE
    d.mkdir(exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H%M%S")
    t = d / ("%s %s" % (stamp, f.name))
    n = 2
    while t.exists():
        t = d / ("%s %s (%d)%s" % (stamp, f.stem, n, f.suffix))
        n += 1
    os.replace(f, t)
    return t


AUF_RX = re.compile(r"^\s*AUFTRAG:\s*(\{.*\})\s*$", re.M)


def parse_auftraege(text):
    """Dokument-Aufträge, die Claude beim Einordnen als Zeile „AUFTRAG: {…}“ zurückgibt."""
    out = []
    for m in AUF_RX.finditer(text or ""):
        try:
            a = json.loads(m.group(1))
        except ValueError:
            continue
        if not isinstance(a, dict):
            continue
        art = str(a.get("art") or "").strip().lower()
        art = {"präsentation": "praesentation", "praesentation": "praesentation", "bericht": "konzept"}.get(art, art)
        if art not in KIND_WORDS:
            art = "praesentation" if re.search(r"folie|präsent|praesent|ppt", json.dumps(a, ensure_ascii=False), re.I) else "konzept"
        brief = str(a.get("auftrag") or "").strip()
        if not brief:
            continue
        q = a.get("quellen") or []
        q = [str(x).strip() for x in (q if isinstance(q, list) else [q]) if str(x).strip()][:6]
        out.append({"art": art, "projekt": str(a.get("projekt") or "").strip(), "kunde": str(a.get("kunde") or "").strip(),
                    "titel": str(a.get("titel") or "").strip()[:80], "auftrag": brief[:4000], "quellen": q})
    return out[:5]


AUFTRAG_REGEL = ("- **Dokument erstellen** (Präsentation, Konzept, Bericht, Brief, Protokoll, Angebot, Memo): erstelle es NICHT selbst. "
                 "Schreib stattdessen ganz am Ende deiner Antwort je Dokument genau eine Zeile in diesem Format (gültiges JSON, eine Zeile):\n"
                 '  AUFTRAG: {"art": "praesentation|konzept|brief|protokoll|angebot|memo", "projekt": "<Projektname exakt aus der Liste unten oder leer>", '
                 '"kunde": "<Organisation oder leer>", "titel": "<kurzer Titel>", "auftrag": "<die Anweisung aus dem Diktat, vollständig und verständlich>", '
                 '"quellen": ["<Vault-Pfad jeder Datei, auf die sich das Diktat bezieht, z. B. ein Transkript oder eine Notiz>"]}\n'
                 "  Workplace startet das Dokument dann selbst mit Vorlage und Quellen, auch als PDF. Vermerke in der Daily Note: „Dokument beauftragt: <Titel>“ "
                 "und trag dafür keine Aufgabe ein.\n")


MEETING_RX = re.compile(r"^\W*TERMIN:\s*(\{.*\})\s*`*\s*$", re.M)
MEETING_RULE = ("- **Termine** (verabredet oder einzutragen, mit einem Tag): trag sie NICHT selbst ein und mach daraus keine Aufgabe. "
                "Schreib ganz am Ende deiner Antwort je Termin genau eine Zeile in diesem Format (gültiges JSON, eine Zeile):\n"
                '  TERMIN: {"title": "<kurzer Titel>", "date": "JJJJ-MM-TT", "start": "<HH:MM oder leer>", "end": "<HH:MM oder leer>", "place": "<Ort oder leer>", '
                '"people": ["<Vorname Nachname>"], "project": "<Projektname exakt aus der Liste unten oder leer>"}\n'
                "  Workplace zeigt ihn am PC als Vorschlag, eingetragen wird er erst nach dem Ja. Nur, was gesagt wurde: ohne Tag kein Termin, sondern eine Aufgabe.\n")


def parse_meetings(text):
    """Termine, die Claude beim Einordnen als Zeile „TERMIN: {…}“ zurückgibt, ungeprüft (conversation.clean_item prüft sie)."""
    out = []
    for m in MEETING_RX.finditer(text or ""):
        try:
            a = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(a, dict) and a not in out:
            out.append(a)
    return out[:10]


def auftrag_prompt(project_names):
    """Diktate am PC: Dokument-Aufträge werden nicht nur notiert, sondern von Workplace gestartet (ab 2.0.56)."""
    names = "\n".join("- " + n for n in project_names[:120]) or "- (keine)"
    return ("\n\n## Aufträge im Diktat\nEnthält das Diktat eine Anweisung an dich, gilt:\n" + AUFTRAG_REGEL +
            "- Andere Anweisungen, die du nicht ausführen darfst (Mails senden, löschen, etwas außerhalb des Vaults): als Aufgabe eintragen.\n\n"
            "Projekte im Workplace:\n" + names)


def handy_prompt(vorname, project_names, spoken="", meetings=False):
    """spoken: Tag der Aufnahme (TT.MM.JJJJ), wenn der PC sie erst später bekommen hat. meetings: Terminvorschläge brauchen die Datenbank."""
    names = "\n".join("- " + n for n in project_names[:120]) or "- (keine)"
    return ("\n\n## Vom Handy\nDieses Diktat kam vom Handy über den Eingang-Ordner. " + (vorname or "Die Person") + " gibt darin oft Anweisungen. Führe sie so aus:\n" +
            ("- **Tag:** Gesprochen wurde das Diktat am %s. Angaben wie „morgen“ oder „nächsten Dienstag“ rechnest du von diesem Tag aus um.\n" % spoken if spoken else "") +
            "- **Aufgabe anlegen:** in die Hauptnotiz des passenden Projekts unter `## Aufgaben` als `- [ ] …` (Frist als 📅 JJJJ-MM-TT). "
            "Jede Aufgabe steht nur EINMAL, in der Projektnotiz; in der Daily Note dann nur „Aufgaben: siehe [[…]]“. Ohne erkennbares Projekt bleibt sie in der Daily Note.\n"
            "- **Notizen, Gesprächsergebnisse, Zusagen, Ideen:** wie oben beschrieben einordnen.\n" + AUFTRAG_REGEL + (MEETING_RULE if meetings else "") +
            "- **Was du nicht ausführen darfst oder kannst** (Mails senden, Termine verschicken, löschen, etwas außerhalb des Vaults): nicht ausführen, "
            "sondern als Aufgabe eintragen mit dem Zusatz „(vom Handy, bitte selbst erledigen)“.\n"
            "- Änderungen, für die die CLAUDE.md eine Rückfrage verlangt: nicht ausführen, sondern als Aufgabe eintragen.\n\n"
            "Projekte im Workplace:\n" + names)
