"""Kalender im ICS-Format lesen (ab 2.14.0): Kalender-Abo, exportierte Datei und Veranstaltungs-Feeds.

Die Regeln für Serientermine, Ausnahmen und Zeitzonen rechnen zwei gepflegte Bausteine (icalendar und recurring-ical-events).
work/place übersetzt nur das Ergebnis: Jeder Beginn und jedes Ende steht danach in deutscher Zeit ohne Zeitzonenangabe.
Uhrzeiten ohne Zeitzone („schwebende Zeiten“) gelten als deutsche Zeit.
"""
import datetime as dt
import re
import threading
from urllib.parse import unquote

NO_END, EXCEPTION = "X-WORKPLACE-NO-END", "X-WORKPLACE-EXCEPTION"      # eigene Merker, der Baustein ergänzt DTEND und RECURRENCE-ID überall
BLOCK = re.compile(r"^BEGIN:%s[ \t]*\r?\n.*?^END:%s[ \t]*(?:\r?\n|\Z)", re.S | re.M)
_lock, _last = threading.Lock(), {}


class Missing(RuntimeError):
    """Ein Baustein ist nicht installiert, etwa weil beim Update das Internet fehlte."""


def _packages():
    try:
        import icalendar
        import recurring_ical_events
        from zoneinfo import ZoneInfo
        return icalendar, recurring_ical_events, ZoneInfo("Europe/Berlin")
    except ImportError as ex:       # auch ZoneInfoNotFoundError unter Windows ohne tzdata
        raise Missing("Der Kalender-Baustein fehlt. Bitte work/place mit Internet noch einmal installieren, deine Daten bleiben erhalten") from ex
    except KeyError as ex:
        raise Missing("Die Zeitzonendaten fehlen. Bitte work/place mit Internet noch einmal installieren, deine Daten bleiben erhalten") from ex


def _blocks(text, name):
    return re.findall(BLOCK.pattern % (name, name), text, BLOCK.flags)


def _calendars(ical, text):
    """Kalender aus dem Text. Ist er im Ganzen nicht lesbar, werden die Termine einzeln gelesen und nur die kaputten ausgelassen."""
    text = text.lstrip("\ufeff")
    if "BEGIN:VEVENT" not in text:
        return []
    try:
        found = [x for x in ical.Calendar.from_ical(text, multiple=True) if x.name == "VCALENDAR"]
        if found:
            return found
    except Exception:
        pass
    zones, out = "".join(_blocks(text, "VTIMEZONE")), []
    whole = ical.Calendar()
    for block in _blocks(text, "VEVENT"):
        for extra in (zones, ""):
            try:
                one = ical.Calendar.from_ical("BEGIN:VCALENDAR\r\n%s%s\r\nEND:VCALENDAR\r\n" % (extra, block))
            except Exception:
                continue
            for x in one.walk("VEVENT"):
                whole.add_component(x)
            break
    if whole.subcomponents:
        out.append(whole)
    return out


def _first(ev, name):
    v = ev.get(name)
    return v[0] if isinstance(v, list) and v else v


def _text(ev, name):
    return re.sub(r"\s*[\r\n]+\s*", " ", str(_first(ev, name) or "")).strip()


def _when(ev, name):
    """(Zeitpunkt, ganztägig) oder (None, False), wenn die Angabe fehlt oder unlesbar ist."""
    try:
        v = getattr(_first(ev, name), "dt", None)
    except Exception:       # der Baustein meldet unlesbare Angaben erst beim Zugriff
        return None, False
    if isinstance(v, dt.datetime):
        return v, False
    return (v, True) if isinstance(v, dt.date) else (None, False)


def _local(v, berlin):
    if not isinstance(v, dt.datetime):
        return dt.datetime.combine(v, dt.time())
    return (v.astimezone(berlin) if v.tzinfo else v).replace(tzinfo=None, microsecond=0)


def _cancelled(ev):
    return _text(ev, "STATUS").upper() == "CANCELLED"


def _too_dense(ev):
    """Wiederholung im Takt von Minuten oder Sekunden: kein Termin, und ein fremder Feed könnte work/place damit lahmlegen."""
    rules = ev.get("RRULE") or []
    for r in rules if isinstance(rules, list) else [rules]:
        if str((r.get("FREQ") or [""])[0]).upper() in ("SECONDLY", "MINUTELY") or any(len(r.get(k) or []) > 1 for k in ("BYMINUTE", "BYSECOND")):
            return True
    return False


def _readable(cal):
    """Termine ohne lesbaren Beginn entfernen und Merker setzen. Verschiedene Termine mit gleicher Kennung bleiben verschieden:
    Sie bekommen für die Rechnung eine eigene Kennung; zurück kommt, welche ursprüngliche dazugehört."""
    seen, uids, keep = {}, {}, []
    for ev in cal.subcomponents:
        if ev.name == "VEVENT":
            if _when(ev, "DTSTART")[0] is None:
                continue
            for name, _ in ev.errors:       # unlesbare Regel oder Endzeit: der Termin bleibt mit dem Rest seiner Angaben stehen
                if name:
                    ev.pop(name, None)
            if _too_dense(ev):
                ev.pop("RRULE")
            if "DTEND" not in ev and "DURATION" not in ev:
                ev[NO_END] = "1"
            if "RECURRENCE-ID" in ev:
                ev[EXCEPTION] = "1"
            uid = _text(ev, "UID")
            if uid and "RECURRENCE-ID" not in ev:
                same = seen.setdefault((uid, str(_first(ev, "SEQUENCE") or 0)), [])
                if same and _when(ev, "DTSTART")[0] not in same:
                    own = "%s#%d" % (uid, len(same) + 1)
                    uids[own], ev["UID"] = uid, own
                same.append(_when(ev, "DTSTART")[0])
        keep.append(ev)
    cal.subcomponents = keep
    return uids


def _occurrences(rie, cal, start, end):
    """Alle Vorkommen im Zeitraum. Eine Serie, die der Baustein nicht rechnen kann, hält die anderen nicht auf."""
    args = {"keep_recurrence_attributes": True, "components": ["VEVENT"], "skip_bad_series": True}
    try:
        return rie.of(cal, **args).between(start, end)
    except Exception:
        pass
    groups, out = {}, []
    for ev in cal.walk("VEVENT"):
        groups.setdefault(_text(ev, "UID") or id(ev), []).append(ev)
    rest = [x for x in cal.subcomponents if x.name != "VEVENT"]
    for group in groups.values():
        one = type(cal)()
        one.update(cal)
        one.subcomponents = rest + group
        try:
            out += rie.of(one, **args).between(start, end)
        except Exception:
            continue
    return out


def events(text, win_start, win_end):
    """Termine im Fenster, je Vorkommen einer Serie ein Eintrag, je Tag eines ganztägigen Termins ein Eintrag."""
    key = (hash(text), len(text), win_start, win_end)
    with _lock:
        if _last.get("key") != key:
            _last.update(key=key, events=_events(text, win_start, win_end))
        return [dict(e) for e in _last["events"]]       # Kopie: Aufrufer ergänzen Angaben an den Terminen


def _events(text, win_start, win_end):
    ical, rie, berlin = _packages()
    out, day = [], dt.timedelta(days=1)
    for cal in _calendars(ical, text):
        uids = _readable(cal)
        for ev in _occurrences(rie, cal, win_start.replace(tzinfo=berlin) - day, win_end.replace(tzinfo=berlin) + day):
            if _cancelled(ev):
                continue
            start, allday = _when(ev, "DTSTART")
            end, moved = _when(ev, "DTEND")[0], _when(ev, "RECURRENCE-ID")[0]
            start, end = _local(start, berlin), _local(end, berlin) if end is not None else None
            moved = _local(moved, berlin) if moved is not None else start
            if allday:
                days = max(1, (end - start).days if end else 1)
                span = [d for d in (start + day * i for i in range(days)) if d <= win_end and d + day > win_start]
                length = day
            else:
                span = [start] if win_start <= start <= win_end else []
                length = end - start if end and end > start else dt.timedelta(hours=1 if NO_END in ev else 0)
            uid = _text(ev, "UID")
            uid = uids.get(uid, uid)
            title = _text(ev, "SUMMARY") or "(ohne Titel)"
            series = any(k in ev for k in ("RRULE", "RDATE", EXCEPTION))
            for t in span:
                at = t if moved == start else moved
                out.append({"start": t.isoformat(timespec="minutes"), "end": (t + length).isoformat(timespec="minutes"),
                            "allday": allday, "title": title, "loc": _text(ev, "LOCATION"), "recurring": series,
                            "busy": _text(ev, "X-MICROSOFT-CDO-BUSYSTATUS").upper(), "private": _text(ev, "CLASS").upper() == "PRIVATE",
                            "follow": title.startswith("Sie folgen"),
                            "kid": "i:" + uid + ("|" + at.isoformat(timespec="minutes") if series else "") if uid else ""})
    out.sort(key=lambda x: (x["start"], not x["allday"]))
    return out


def feed_events(text, today=None):
    """Veranstaltungen aus einem Feed, je Veranstaltung ein Eintrag. Eine Serie steht mit ihrem nächsten Termin in der Liste."""
    ical, rie, berlin = _packages()
    out = []
    begin = dt.datetime.combine(today or dt.date.today(), dt.time(), tzinfo=berlin)
    for cal in _calendars(ical, text):
        _readable(cal)
        every = [ev for ev in cal.walk("VEVENT")]
        series = {_text(ev, "UID") for ev in every if ("RRULE" in ev or "RDATE" in ev) and _text(ev, "UID")}
        following = {}
        if series:
            for ev in _occurrences(rie, cal, begin, begin + dt.timedelta(days=366)):
                if _text(ev, "UID") in series and not _cancelled(ev):
                    old = following.get(_text(ev, "UID"))
                    if old is None or _local(_when(ev, "DTSTART")[0], berlin) < _local(_when(old, "DTSTART")[0], berlin):
                        following[_text(ev, "UID")] = ev
        for ev in every:
            uid = _text(ev, "UID")
            if _cancelled(ev) or (uid in series and EXCEPTION in ev):
                continue
            out.append(_feed_entry(following.get(uid, ev), berlin))
    return out


def _feed_entry(ev, berlin):
    start, allday = _when(ev, "DTSTART")
    end, length = _when(ev, "DTEND")[0], getattr(_first(ev, "DURATION"), "dt", None)
    s = _local(start, berlin)
    e = _local(end, berlin) if end is not None else s + length if isinstance(length, dt.timedelta) else s
    last = (e - dt.timedelta(days=1)).date() if allday and e > s else e.date()
    organizer = _first(ev, "ORGANIZER")
    cats = ev.get("CATEGORIES") or []
    cats = [str(c) for x in (cats if isinstance(cats, list) else [cats]) for c in getattr(x, "cats", [x])]
    return {"von": s.date().isoformat(), "bis": max(last, s.date()).isoformat(),
            "zeit": None if allday else s.strftime("%H:%M") + ("–" + e.strftime("%H:%M") if e > s else ""),
            "title": _text(ev, "SUMMARY") or "(ohne Titel)", "ort": _text(ev, "LOCATION"),
            "veranstalter": unquote(str(getattr(organizer, "params", {}).get("CN", ""))).strip(),
            "link": _text(ev, "URL"), "cats": [c.strip() for c in cats if c.strip()], "desc": _text(ev, "DESCRIPTION")[:420]}
