"""Tageshinweis „Daran hast du noch nicht gedacht“.

Einmal am Tag sucht Workplace in den eigenen Daten nach einer Sache, die leicht untergeht: eine Zusage über der Frist,
ein Kunde, der still geworden ist, ein Angebot ohne Bewegung, ein Wiedersehen nach langer Zeit, eine volle Inbox,
viele Aufgaben ohne Datum,
eine Lücke in den Daily Notes oder Sicherungen, die den Cloud-Ordner füllen. Gezeigt wird genau ein Hinweis mit Beleg.

„Passt so“ blendet den Hinweis für immer aus, „Später“ für sieben Tage, „Aufgabe daraus“ legt eine Aufgabe an.
Der Hinweis des Tages bleibt bis Mitternacht derselbe (gespeichert in state.json unter „hint“). Seine Zahlen folgen dem
aktuellen Stand, und wenn der Anlass erledigt ist, kommt der nächste Hinweis (auffrischen).
"""
import datetime as dt
import hashlib

import tasks

V = 3        # Stand der Regeln; ändert er sich, wird der Hinweis des Tages neu berechnet (falls noch nicht beantwortet)
FEHLER = []   # Regeln, die beim letzten Lauf mit einem Fehler abgebrochen sind (für das Protokoll)
CLOUD = ("onedrive", "nextcloud", "dropbox", "icloud", "google drive", "owncloud")


def _d(s):
    try:
        return dt.date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None


def _short(t, n=110):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def _kontakt_daily(k, data):
    """Daten der Daily Notes, die eine Person dieser Organisation nennen oder ihr Kürzel-Tag tragen.
    Gesprächsnotizen liegen oft bei einem anderen Projekt (z. B. beim Auftraggeber), der Kontakt zählt trotzdem."""
    names = [str(p.get("name") or "").lower() for p in k.get("people") or [] if not p.get("other") and " " in str(p.get("name") or "")]
    kurz = str((k.get("org") or {}).get("kurz") or "").lower()
    out = []
    for dn in (data.get("dailyAll") or []) + (data.get("dailies") or []):
        tags = [str(t).lower() for t in dn.get("tags") or []]
        blob = " ".join(str(dn.get(f) or "") for f in ("title", "lead", "heads", "kontakte", "body")).lower()
        if (kurz and any(t == kurz or t.startswith(kurz + "-") for t in tags)) or any(n in blob for n in names):
            x = _d(dn.get("date"))
            if x:
                out.append(x)
    return out


def inbox_teile(data):
    """Was in der Inbox liegt, je Bereich. Dieselbe Zählung wie eingangN() in web/cockpit.html."""
    e = data.get("eingang") or {}
    return {"Sprachnotizen": 1 if str(e.get("voice") or "").strip() else 0, "Brain Dump": len(e.get("braindump") or []), "Inbox Upload": len(e.get("upload") or [])}


def kandidaten(data, today, bk=None):
    """Alle möglichen Hinweise mit Punktzahl (höher = wichtiger). data = Ergebnis von build_ui()."""
    out, fehler = [], []

    def add(k, score, titel, beleg, task="", proj="", act=None, art=""):
        out.append({"k": k, "score": round(score, 1), "t": titel, "b": beleg, "task": task, "proj": proj or "", "act": act, "art": art})

    # 1. Eigene Zusagen, deren Frist seit mindestens einer Woche vorbei ist
    try:
        for z in data.get("zusall") or []:
            due = _d(z.get("due"))
            if not z.get("mine") or not due or (today - due).days < 7 or not tasks.late(z, today.isoformat()):
                continue
            n = (today - due).days
            wer = z.get("person") or "jemandem"
            # Zusagen stehen ohnehin unter „Zu tun heute“: etwas weniger Gewicht
            add("zus:" + str(z.get("id")), 35 + min(n, 60) / 2, "Eine Zusage ist seit %d Tagen über der Frist" % n,
                "Du hast %s zugesagt: „%s“ (bis %s)." % (wer, _short(z.get("text")), due.strftime("%d.%m.")),
                task="Zusage an %s klären: %s" % (wer, _short(z.get("text"), 80)), proj=z.get("project") or "", art="Zusage")
    except Exception as e:  # eine fehlerhafte Regel soll die anderen nicht verhindern
        fehler.append("%s: %s" % (type(e).__name__, e))

    # 2.–4. Kunden und ihre laufenden Projekte
    try:
        rollen = data.get("rollen") or {}     # Projekte mit Rolle „Mitarbeit“ oder „Expertise auf Abruf“ gelten nie als vernachlässigt
        for k in data.get("kunden") or []:
            act = [p for p in k.get("proj") or [] if p.get("group") == "active" and rollen.get(p.get("name")) not in ("mitarbeit", "experte")]
            if not act:
                continue
            dates = [_d(t.get("date")) for t in k.get("talks") or []] + [_d((p.get("last_talk") or {}).get("date")) for p in act]
            dates.append(_d((k.get("org") or {}).get("letzter")))      # Kalendertermine und Notizen der Projekte
            dates = [x for x in dates if x] + _kontakt_daily(k, data)   # auch Daily Notes, in denen Personen der Organisation vorkommen
            last = max(dates) if dates else None
            if last and (today - last).days >= 35:
                n = (today - last).days
                add("still:" + k["name"], 30 + min(n, 120) / 2, "%s ist still geworden" % k["name"],
                    "Letzter Kontakt laut Gesprächs- und Daily Notes am %s (vor %d Tagen), dabei läuft „%s“." % (last.strftime("%d.%m.%Y"), n, act[0]["name"]),
                    task="Kurz bei %s melden (%s)" % (k["name"], act[0]["name"]), proj=act[0]["name"], art="Kunde")
            for p in act:
                st = str(p.get("status") or "")
                m = _d(p.get("mtime"))
                if "angebot" in st.lower() and m and (today - m).days >= 14:
                    n = (today - m).days
                    add("angebot:" + p["name"], 45 + min(n, 60) / 2, "Das Angebot „%s“ liegt seit %d Tagen" % (p["name"], n),
                        "Phase „%s“, letzte Änderung im Projektordner am %s." % (st, m.strftime("%d.%m.")),
                        task="Beim Kunden zum Angebot %s nachfassen" % p["name"], proj=p["name"], art="Angebot")
                elif not p.get("todos") and not p.get("next_event") and st not in ("Idee", ""):
                    add("schritt:" + p["name"], 22, "„%s“ hat keinen nächsten Schritt" % p["name"],
                        "Phase „%s“, aber keine offene Aufgabe und kein Termin im Projekt." % st,
                        task="Nächsten Schritt für %s festlegen" % p["name"], proj=p["name"], art="Projekt")
    except Exception as e:  # eine fehlerhafte Regel soll die anderen nicht verhindern
        fehler.append("%s: %s" % (type(e).__name__, e))

    # 5. Wiedersehen nach langer Zeit (Termin in den nächsten sieben Tagen)
    try:
        for e in data.get("upcoming") or []:
            s = _d(e.get("start"))
            if not s or s < today or (s - today).days > 7:
                continue
            for pp in e.get("people") or []:
                pp = pp if isinstance(pp, dict) else {"name": str(pp)}
                last = _d(pp.get("last"))
                if last and (today - last).days >= 150:
                    add("wieder:%s:%s" % (pp.get("name"), s.isoformat()), 40, "Du triffst %s nach langer Zeit wieder" % pp.get("name"),
                        "Termin „%s“ am %s. Letzter Kontakt laut Notizen am %s." % (_short(e.get("title"), 60), s.strftime("%d.%m."), last.strftime("%d.%m.%Y")),
                        task="Vor dem Termin: Was ist seit %s bei %s passiert?" % (last.strftime("%m/%Y"), pp.get("name")),
                        proj=e.get("project") or "", art="Termin")
    except Exception as e:  # eine fehlerhafte Regel soll die anderen nicht verhindern
        fehler.append("%s: %s" % (type(e).__name__, e))

    # 6. Volle Inbox: gezählt wird genau das, was die Seite „Inbox“ zeigt
    try:
        teile = inbox_teile(data)
        n = sum(teile.values())
        if n >= 10:
            add("inbox:%d" % (n // 10), 20 + min(n, 80) / 4, "In der Inbox liegen %d Dinge" % n,
                ", ".join("%s: %d" % (k, v) for k, v in teile.items() if v) + ". Je länger sie liegen, desto weniger weißt du noch, worum es ging.",
                task="30 Minuten Inbox leeren", act=["page", "eingang", "Zur Inbox"], art="Inbox")
    except Exception as e:  # eine fehlerhafte Regel soll die anderen nicht verhindern
        fehler.append("%s: %s" % (type(e).__name__, e))

    # 6b. Viele Aufgaben ohne Datum: gezählt wie auf der Seite „Aufgaben › Nach Datum“ (boardT, ohne Zusagen anderer)
    try:
        ohne = sum(1 for t in data.get("boardT") or [] if t.get("col") == "inbox")
        alt = sum(1 for t in data.get("boardT") or [] if t.get("col") == "cleanup")
        if ohne + alt >= 30:
            add("datum:%d" % ((ohne + alt) // 10), 20 + min(ohne + alt, 80) / 4, "%d Aufgaben haben kein aktuelles Datum" % (ohne + alt),
                "Ohne Datum: %d, Datum im Text vorbei: %d. Unter „Nach Datum“ lassen sie sich zusammen verschieben oder ins Archiv legen." % (ohne, alt),
                task="30 Minuten Aufgaben ohne Datum sortieren", act=["datum", "", "Nach Datum öffnen"], art="Aufgaben")
    except Exception as e:  # eine fehlerhafte Regel soll die anderen nicht verhindern
        fehler.append("%s: %s" % (type(e).__name__, e))

    # 7. Lücke in den Daily Notes (Arbeitstage vor heute ohne Notiz)
    try:
        ds = sorted({x for x in (_d(y.get("date")) for y in data.get("dailies") or []) if x})
        if ds:
            last = ds[-1]
            gap = sum(1 for i in range(1, (today - last).days) if (last + dt.timedelta(i)).weekday() < 5)
            if gap >= 3:
                add("daily:" + last.isoformat(), 35, "Seit %s keine Daily Note" % last.strftime("%d.%m."),
                    "%d Arbeitstage ohne Notiz. Was in Gesprächen gesagt wurde, findet Workplace später nicht mehr." % gap,
                    task="Daily Notes seit %s nachtragen (einsprechen genügt)" % last.strftime("%d.%m."), art="Daily")
    except Exception as e:  # eine fehlerhafte Regel soll die anderen nicht verhindern
        fehler.append("%s: %s" % (type(e).__name__, e))

    # 8. Sicherungen, die wachsen (dieser Hinweis löscht nichts)
    try:
        if bk and bk.get("count") and (bk.get("size_mb") or 0) >= 10000:
            d = str(bk.get("dir") or "").lower()
            cloud = next((c for c in CLOUD if c in d), "")
            per = bk["size_mb"] / max(1, bk["count"]) / 1000
            gb = ("%.0f" % (bk["size_mb"] / 1000))
            auto = bk.get("clean")
            if cloud:
                beleg = ("%d Zip-Dateien im %s-Ordner, je etwa %s GB. " % (bk["count"], cloud.title(), ("%.1f" % per).replace(".", ","))
                         + ("Alte löscht work/place nach deinen Vorgaben. Jede neue wird vollständig hochgeladen. " if auto else
                            "Alte Sicherungen bleiben liegen, der Ordner wächst mit jedem Lauf und wird jedes Mal hochgeladen. ")
                         + "Eine Sicherung im selben Cloud-Ordner schützt auch nicht, wenn dort etwas schiefgeht.")
            else:
                beleg = ("%d Zip-Dateien, je etwa %s GB. " + ("Kürzere Fristen sparen Platz: Einstellungen › Sicherung." if auto else "Alte Sicherungen bleiben liegen. Unter Einstellungen › Sicherung kannst du sie nach einer Frist löschen lassen.")) % (bk["count"], ("%.1f" % per).replace(".", ","))
            add("sicherung:%d" % int(bk["size_mb"] // 10000), 60 if cloud else 30, "Deine Sicherungen belegen %s GB" % gb, beleg,
                act=["stTabGo", "sicher", "Sicherung ansehen"], art="Sicherung")
    except Exception as e:  # eine fehlerhafte Regel soll die anderen nicht verhindern
        fehler.append("%s: %s" % (type(e).__name__, e))
    FEHLER[:] = fehler
    if fehler and not out:
        raise RuntimeError("; ".join(fehler))
    return out


def _stamm(k):
    """Schlüssel ohne die Zehnerstufe: „inbox:3“ und „inbox:2“ sind derselbe Hinweis mit neuer Zahl."""
    a = str(k or "").split(":")[0]
    return a if a in ("inbox", "datum", "sicherung") else str(k or "")


def auffrischen(h, cands):
    """Hinweis des Tages mit den Zahlen von jetzt. None, wenn es den Anlass nicht mehr gibt."""
    x = next((c for c in cands if _stamm(c["k"]) == _stamm(h.get("k"))), None)
    return dict(h, **{f: x[f] for f in ("k", "t", "b", "task", "proj", "act")}) if x else None


def pick(cands, st, today):
    """Hinweis des Tages: bleibt den ganzen Tag gleich. Was in den letzten fünf Tagen schon dran war, kommt erst später wieder."""
    iso = today.isoformat()
    h = st.get("hint") or {}
    if h.get("date") == iso and (h.get("v") == V or h.get("done")):
        return h
    ok = set(st.get("hint_ok") or [])
    later = st.get("hint_later") or {}
    hist = st.get("hint_hist") or []
    recent = {x.get("k") for x in hist if (_d(x.get("date")) or today) >= today - dt.timedelta(days=5)}
    arts = {x.get("art") for x in hist if (_d(x.get("date")) or today) >= today - dt.timedelta(days=2) and x.get("date") != iso}
    base = [c for c in cands if c["k"] not in ok and str(later.get(c["k"], "")) <= iso]
    pool = [c for c in base if c["k"] not in recent] or base
    pool = [c for c in pool if c["art"] not in arts] or pool          # Abwechslung: nicht zwei Tage hintereinander dieselbe Art
    mute = set(st.get("hint_mute") or [])                              # gelernt: diese Arten nur, wenn sonst nichts ansteht
    pool = [c for c in pool if c["art"] not in mute] or pool
    if not pool:
        return {"date": iso, "none": True}
    # höchste Punktzahl gewinnt; bei Gleichstand entscheidet ein Würfel, der am selben Tag gleich fällt
    best = max(pool, key=lambda c: (c["score"], hashlib.sha1((iso + c["k"]).encode()).hexdigest()))
    return dict(best, date=iso, more=len(pool) - 1)
