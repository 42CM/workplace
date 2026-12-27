"""Change requests of a project (from 2.3.0): what the client wants differently, compared with what is agreed.

A request is a list of single changes (record, field, old value, new value). As long as it is a draft the old values follow the plan. When it
is sent they are kept. Only the consent of the client, entered with person and day, changes the plan: all changes, a new version of the
agreed plan (baseline) and the state of the request in one step. If the plan moved in between, nothing happens and the window says where.
Taking the consent back restores everything, as long as nothing was billed since.
"""
import datetime as dt
import json

import contracts
import offer
import project_plan as P
import project_schema as schema

STATUS = {"draft": "In Vorbereitung", "sent": "Beim Kunden", "accepted": "Vereinbart", "rejected": "Abgelehnt"}
# what a request may change, with the name people read
FIELDS = {"work_package": {"name": "Name", "description": "Beschreibung", "result": "Ergebnis", "done_when": "Fertig, wenn", "planned_days": "Personentage", "price_cents": "Preis netto", "expenses_cents": "Sachkosten",
                           "starts_on": "Beginn", "ends_on": "Ende", "responsible_id": "Verantwortlich", "optional": "Optional", "deleted": "Entfällt"},
          "milestone": {"name": "Name", "due_on": "Termin"},
          "contract": {"cap_cents": "Obergrenze netto", "starts_on": "Laufzeit von", "ends_on": "Laufzeit bis"},
          "team_member": {"joins": "Kommt ins Team", "leaves": "Verlässt das Team"}}
NEW = "new:"


def _items(k, rid):
    L = P._rows(k, "SELECT * FROM change_item WHERE change_id = ? AND deleted IS NULL ORDER BY created, rowid", rid)
    for x in L:
        x["old"], x["new"] = (json.loads(x[f]) if x[f] else None for f in ("old_value", "new_value"))
    return L


def _request(k, pid, rid, *states):
    r = P._row(k, "change_request", {"id": rid})
    if not r or r["deleted"] or P._owner(k, "change_request", r) != pid:
        raise k.Error("Änderungsantrag nicht gefunden. Bitte neu laden.")
    if states and r["status"] not in states:
        raise k.Error("Dieser Änderungsantrag ist schon %s. Er lässt sich so nicht mehr ändern." % {"accepted": "vereinbart", "sent": "beim Kunden", "rejected": "abgelehnt", "draft": "wieder in Vorbereitung"}[r["status"]])
    return r


def _live(k, pid, x):
    """The value a change starts from, as it is now. Raises when the record is gone."""
    if x["target_table"] == "team_member":
        return None
    if str(x["target_id"]).startswith(NEW):
        return None
    r = P._row(k, x["target_table"], {"id": x["target_id"]})
    if not r or r["deleted"] or P._owner(k, x["target_table"], r) != pid:
        raise k.Error("Ein Eintrag dieses Änderungsantrags wurde inzwischen gelöscht. Nimm ihn aus dem Antrag heraus.")
    return 0 if x["field"] == "deleted" else r[x["field"]]


# ------------------------------------------------------------------ writing
def create(k, project, title, contract="", reason="", log=""):
    """New request for a contract. log: an entry of the log ("Der Kunde möchte …") it grows out of; its days become a new package in the request."""
    pid, x = P.project_id(k, project), None
    if log:
        x = P._row(k, "log_entry", {"id": log})
        if not x or x["deleted"] or x["projekt_id"] != pid or x["kind"] != "change":
            raise k.Error("Eintrag nicht gefunden. Bitte neu laden.")
        title, reason = title or x["text"][:120], reason or x["text"]
    title = P._line(title, 200)
    if len(title) < 2:
        raise k.Error("Bitte einen Namen eintragen.")
    with k.lock, k._tx():
        e = P._Edit(k)
        c = P._row(k, "contract", {"id": contract}) if contract else contracts.ensure(k, e, pid)
        if not c or c["deleted"] or c["projekt_id"] != pid:
            raise k.Error("Auftrag nicht gefunden")
        n = (k.db.execute("SELECT max(number) FROM change_request WHERE contract_id = ?", (c["id"],)).fetchone()[0] or 0) + 1
        rid = schema.new_id("chr")
        e.put("change_request", {"id": rid}, {"contract_id": c["id"], "number": n, "title": title, "reason": str(reason or "").strip()[:5000]})
        if x and ((x["extra_days"] or 0) > 0 or (x["extra_cents"] or 0) > 0):
            v = {"name": title[:80], "planned_days": x["extra_days"] if (x["extra_days"] or 0) > 0 else None, "price_cents": x["extra_cents"] if (x["extra_cents"] or 0) > 0 else None, "result": x["action"]}
            _write(k, e, pid, rid, "work_package", NEW + "1", v)
        e.log(pid, "angelegt", "Änderungsantrag %d angelegt: %s" % (n, title))
    return rid


def _write(k, e, pid, rid, table, target, values):
    """Put new values for one record into a request. A value that equals the present one takes the change out again."""
    if table not in FIELDS or any(f not in FIELDS[table] for f in values):
        raise k.Error("Das lässt sich über einen Änderungsantrag nicht ändern.")
    target, have = str(target or ""), {(x["target_table"], x["target_id"], x["field"]): x for x in _items(k, rid)}
    new = target.startswith(NEW)
    if new and table != "work_package":
        raise k.Error("Das lässt sich über einen Änderungsantrag nicht ändern.")
    if table == "team_member":
        _, person = k.find(target, "person")
        if not person:
            raise k.Error("„%s“ gibt es noch nicht unter Kontakte. Bitte zuerst anlegen." % P._line(target, 80))
        target, clean = person["id"], {f: 1 if v else None for f, v in values.items()}
    else:
        plain = {f: v for f, v in values.items() if f != "deleted"}
        clean = P._check(k, pid, table, plain)
        if "deleted" in values:
            clean["deleted"] = 1 if values["deleted"] not in (None, "", 0, "0", False) else 0
    if table == "work_package" and "planned_days" in clean and not new and P._children(k, target):
        raise k.Error("Dieses Paket hat Unterpakete, seine Tage ergeben sich daraus. Ändere den Preis, oder plane ein neues Paket.")
    for f, v in clean.items():
        x = have.get((table, target, f))
        now = _live(k, pid, {"target_table": table, "target_id": target, "field": f})
        same = v in (None, "") if new or table == "team_member" else (v if v != "" else None) == (now if now != "" else None)
        if same:
            if x:
                e.put("change_item", {"id": x["id"]}, {"deleted": P._now()})
        elif x:
            e.put("change_item", {"id": x["id"]}, {"new_value": json.dumps(v, ensure_ascii=False), "old_value": json.dumps(now, ensure_ascii=False)})
        else:
            e.put("change_item", {"id": schema.new_id("chi")}, {"change_id": rid, "target_table": table, "target_id": target, "field": f, "old_value": json.dumps(now, ensure_ascii=False), "new_value": json.dumps(v, ensure_ascii=False)})


def _periods(k, pid, rid):
    """No record may end before it begins once the request is carried out."""
    for (table, target), F in _by_record(_items(k, rid)).items():
        if "starts_on" in F or "ends_on" in F:
            P._period(k, {f: F[f] if f in F else None if target.startswith(NEW) else _live(k, pid, {"target_table": table, "target_id": target, "field": f}) for f in ("starts_on", "ends_on")})


def change(k, project, rid, table="", target="", values=None, head=None):
    """Edit a draft: title and reason (head), or the new values for one record. target "new" adds a package that does not exist yet."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        r, e = _request(k, pid, rid, "draft"), P._Edit(k)
        if head:
            h = {f: str(head[f] or "").strip() for f in ("title", "reason") if f in head}
            if len(h.get("title", "ok")) < 2:
                raise k.Error("Bitte einen Namen eintragen.")
            e.put("change_request", {"id": rid}, h)
        if table:
            if target == "new":
                used = [int(x["target_id"][len(NEW):]) for x in P._rows(k, "SELECT target_id FROM change_item WHERE change_id = ? AND target_id LIKE 'new:%'", rid)]
                target = NEW + str(max(used or [0]) + 1)
                if len(P._line((values or {}).get("name"))) < 2:
                    raise k.Error("Bitte einen Namen eintragen.")
            _write(k, e, pid, rid, table, target, values or {})
            _periods(k, pid, rid)
        e.log(pid, "geändert", "Änderungsantrag %d geändert: %s" % (r["number"], r["title"]))
    return target


def drop(k, project, rid, item=""):
    """Take one change out of a draft (with item: all changes of the same record), or delete the whole draft."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        r, e = _request(k, pid, rid, "draft", "rejected"), P._Edit(k)
        L = _items(k, rid)
        if item:
            r = _request(k, pid, rid, "draft")
            x = next((x for x in L if x["id"] == item), None)
            if not x:
                raise k.Error("Eintrag nicht gefunden. Bitte neu laden.")
            L = [y for y in L if y is x or (str(x["target_id"]).startswith(NEW) and y["target_id"] == x["target_id"] and x["field"] == "name")]
        for x in L:
            e.put("change_item", {"id": x["id"]}, {"deleted": P._now()})
        if not item:
            e.put("change_request", {"id": rid}, {"deleted": P._now()})
        e.log(pid, "geändert" if item else "gelöscht", "Änderungsantrag %d %s: %s" % (r["number"], "geändert" if item else "gelöscht", r["title"]))


def _day(k, day):
    try:
        day = dt.date.fromisoformat(str(day or P._today())[:10]).isoformat()
    except ValueError:
        raise k.Error("Datum: Datum nicht lesbar (%s)" % day)
    if day > P._today():
        raise k.Error("Das Datum liegt in der Zukunft.")
    return day


def set_status(k, project, rid, status, day="", person=""):
    """draft ↔ sent, then accepted or rejected. Accepting needs the person who agreed and the day, and carries the changes out."""
    pid = P.project_id(k, project)
    allowed = {"sent": ("draft",), "draft": ("sent", "rejected"), "rejected": ("sent", "draft"), "accepted": ("sent", "draft")}
    if status not in allowed:
        raise k.Error("Unbekannter Stand für diesen Antrag.")
    with k.lock, k._tx():
        r, e, day = _request(k, pid, rid, *allowed[status]), P._Edit(k), _day(k, day)
        L = _items(k, rid)
        if status in ("sent", "accepted") and not L:
            raise k.Error("In diesem Antrag steht noch keine Änderung.")
        if status in ("sent", "accepted"):
            _periods(k, pid, rid)
        v, e.agreed = {"status": status}, True
        if status == "sent" or (status == "accepted" and r["status"] == "draft"):
            for x in L:                 # from now on the client decides about exactly these values
                now = json.dumps(_live(k, pid, x), ensure_ascii=False)
                if x["old_value"] != now:
                    e.put("change_item", {"id": x["id"]}, {"old_value": now})
                    x["old"] = json.loads(now)
            v["sent_on"] = day
        if status == "draft":
            v.update(sent_on=None, decided_on=None, decided_by_id=None)
        if status in ("accepted", "rejected"):
            who = k.find(person, "person")[1] if person else None
            if status == "accepted" and not who:
                raise k.Error("Wer hat zugestimmt? Bitte eine Person aus den Kontakten wählen.")
            if r["sent_on"] and day < r["sent_on"]:
                raise k.Error("Die Entscheidung liegt vor dem Versand (%s)." % offer.day(r["sent_on"]))
            v.update(decided_on=day, decided_by_id=who["id"] if who else None)
        if status == "accepted":
            _carry_out(k, e, pid, r, L)
        e.put("change_request", {"id": rid}, v)
        e.log(pid, "geändert", "Änderungsantrag %d %s: %s" % (r["number"], STATUS[status][:1].lower() + STATUS[status][1:] if status != "draft" else "wieder in Vorbereitung", r["title"]))


def _carry_out(k, e, pid, r, items):
    v = P.view(k, pid)
    c = P._row(k, "contract", {"id": r["contract_id"]})
    moved = [x for x in items if x["target_table"] != "team_member" and not str(x["target_id"]).startswith(NEW) and _plain(_live(k, pid, x)) != _plain(x["old"])]
    if moved:
        x = moved[0]
        raise k.Error("Der Plan hat sich seit dem Versand geändert („%s“, %s). Setz den Antrag wieder auf „In Vorbereitung“ und prüfe die Werte." % (_target_name(k, x, items), FIELDS[x["target_table"]][x["field"]]))
    before = _agreed_packages(k, v, c)
    if not contracts.baselines(k, c["id"]):
        contracts.fix_baseline(k, e, c["id"], "Stand vor der ersten Änderung", before)
    ids = {}
    for (table, target), F in _by_record(items).items():
        if table == "team_member":
            _team(k, e, pid, target, F)
        elif F.get("deleted"):
            _remove_package(k, e, pid, target)
        elif target.startswith(NEW):
            ids[target] = P._put(k, e, pid, table, dict({f: x for f, x in F.items() if x is not None}, **({} if v["main"] and c["id"] == v["main"]["id"] else {"contract_id": c["id"]})))
        else:
            P._put(k, e, pid, table, F, target)
    after = applied(before, items, {a["id"]: a for a in v["packages"]}, _rate(k, v, c))
    contracts.fix_baseline(k, e, c["id"], "Änderungsantrag %d: %s" % (r["number"], r["title"]), [dict(a, id=ids.get(a["id"], a["id"])) for a in after], r["id"])


def _plain(x):
    return None if x == "" else x


def _by_record(items):
    out = {}
    for x in items:
        out.setdefault((x["target_table"], x["target_id"]), {})[x["field"]] = x["new"]
    return out


def _team(k, e, pid, person, F):
    if F.get("joins"):
        P._put(k, e, pid, "team_member", {"person_id": k.name_of("person", person)})
    elif F.get("leaves"):
        busy = P._rows(k, "SELECT name FROM work_package WHERE projekt_id = ? AND responsible_id = ? AND deleted IS NULL AND status IN ('open','active')", pid, person)
        if busy:
            raise k.Error("%s ist noch für „%s“ verantwortlich. Trag dort zuerst jemand anderen ein." % (k.name_of("person", person), busy[0]["name"]))
        for t in ("team_member", "beteiligt"):
            e.put(t, {"projekt_id": pid, "person_id": person}, None)


def _remove_package(k, e, pid, rid):
    a = P._row(k, "work_package", {"id": rid})
    if P._booked(k, rid) or any(P._booked(k, x["id"]) for x in P._children(k, rid)):
        raise k.Error("Auf „%s“ ist Aufwand gebucht. Es kann nicht entfallen. Setz stattdessen die Personentage auf den geleisteten Stand." % a["name"])
    P._needed_by_others(k, "work_package", a)
    e.put("work_package", {"id": rid}, {"deleted": P._now()})
    P._release(k, e, "work_package", rid)
    if a["milestone_id"]:
        P._milestone_state(k, e, a["milestone_id"])


def withdraw(k, project, rid):
    """The consent was entered by mistake: everything as before, if nothing was billed or booked on it since."""
    pid = P.project_id(k, project)
    _request(k, pid, rid, "accepted")
    for r in P._rows(k, "SELECT nr, nachher FROM protokoll WHERE typ = ? AND ref_id = ? AND zurueck IS NULL AND aktion <> 'zurückgenommen' AND nachher LIKE ? ORDER BY nr DESC", P.LOG_TYPE, pid, "%" + rid + "%"):
        if any(t == "change_request" and key["id"] == rid and a and a["status"] == "accepted" for t, key, a in json.loads(r["nachher"])["rows"]):
            return k.undo(r["nr"])
    raise k.Error("Der Eintrag dazu ist nicht mehr im Protokoll.")


def may_undo(k, after, before=()):
    """Called before anything is taken back. Raises when an agreed plan has moved on since."""
    for t, key, b in before:            # an acceptance would come back that was taken back once: another one may hold its place by now
        if t == "baseline" and b and k.db.execute("SELECT 1 FROM baseline WHERE contract_id = ? AND version >= ? AND id <> ?", (b["contract_id"], b["version"], key["id"])).fetchone():
            raise k.Error("Inzwischen ist etwas anderes vereinbart. Nimm zuerst diese Vereinbarung zurück.")
    for t, key, a in after:
        if t == "baseline" and a and k.db.execute("SELECT 1 FROM baseline WHERE contract_id = ? AND version > ?", (a["contract_id"], a["version"])).fetchone() and \
                not any(x[0] == "baseline" and x[2] and x[2]["version"] > a["version"] for x in after):
            raise k.Error("Danach wurde schon eine weitere Änderung vereinbart. Nimm zuerst diese zurück.")
        if t == "change_request" and a and a["status"] == "accepted":
            packages = [key["id"] for t, key, _ in after if t == "work_package"]
            later = k.db.execute("SELECT 1 FROM invoice WHERE contract_id = ? AND deleted IS NULL AND status <> 'cancelled' AND cancels_id IS NULL AND created >= ?", (a["contract_id"], a["changed"])).fetchone()
            if later or any(P._billed(k, "package_id", x) for x in packages):
                raise k.Error("Auf Grundlage dieser Änderung gibt es schon eine Rechnung. Lösch den Entwurf oder storniere die Rechnung zuerst.")


# ------------------------------------------------------------------ reading
def _rate(k, v, c):
    if v["main"] and c["id"] == v["main"]["id"]:
        return ((v["accepted"] or {}).get("costs") or v["costs"])["rate"]
    return contracts.day_cents(k, c)


def _agreed_packages(k, v, c):
    """The packages of a contract as agreed so far: latest baseline, accepted offer, or the plan as it is."""
    b = contracts.baselines(k, c["id"])
    if b:
        return [{"id": p["package_id"], "name": p["name"], "starts_on": p["starts_on"], "ends_on": p["ends_on"], "days": p["days"], "sum": p["cents"] or 0, "optional": bool(p["optional"])} for p in b[-1]["packages"]]
    main = bool(v["main"]) and c["id"] == v["main"]["id"]
    if main and v["accepted"]:
        return [{f: a[f] for f in ("id", "name", "starts_on", "ends_on", "days", "sum", "optional")} for a in v["accepted"]["packages"]]
    rate = _rate(k, v, c)
    return [{"id": a["id"], "name": a["name"], "starts_on": a["starts_on"], "ends_on": a["ends_on"], "days": a["planned_days"], "sum": offer.price(a, rate), "optional": bool(a["optional"])}
            for a in v["packages"] if (a["contract_id"] or (v["main"] or {}).get("id")) == c["id"]]


def applied(packages, items, plan, rate):
    """The agreed packages with the changes of a request. Pure calculation, the plan itself is not touched. Only what the request names changes."""
    out, records = [dict(a) for a in packages], {t: F for (table, t), F in _by_record(items).items() if table == "work_package"}
    have = {a["id"] for a in out}
    for t, F in records.items():
        if t.startswith(NEW):
            out.append({"id": t, "name": F.get("name") or "", "starts_on": F.get("starts_on"), "ends_on": F.get("ends_on"), "days": F.get("planned_days"), "optional": bool(F.get("optional")),
                        "sum": offer.price({"price_cents": F.get("price_cents"), "planned_days": F.get("planned_days"), "expenses_cents": F.get("expenses_cents")}, rate)})
            continue
        if t not in have and t in plan:     # was in the plan, but never agreed: with the change it becomes part of the agreement
            a = plan[t]
            out.append({"id": t, "name": a["name"], "starts_on": a["starts_on"], "ends_on": a["ends_on"], "days": a["planned_days"], "optional": bool(a["optional"]), "sum": offer.price(a, rate)})
        a = next((a for a in out if a["id"] == t), None)
        if not a:
            continue
        for f, g in (("name", "name"), ("starts_on", "starts_on"), ("ends_on", "ends_on"), ("planned_days", "days"), ("optional", "optional")):
            if f in F:
                a[g] = F[f]
        if {"planned_days", "price_cents", "expenses_cents"} & set(F):
            p = plan.get(t) or {}
            a["sum"] = offer.price({"price_cents": F["price_cents"] if "price_cents" in F else p.get("price_cents"), "planned_days": a["days"], "expenses_cents": F.get("expenses_cents", p.get("expenses_cents"))}, rate)
    return [a for a in out if not (records.get(a["id"]) or {}).get("deleted")]


def _sums(L):
    L = [a for a in L if not a["optional"]]
    return {"days": offer.total(a["days"] for a in L), "net_cents": sum(a["sum"] for a in L), "ends_on": max([a["ends_on"] for a in L if a["ends_on"]] or [None], key=lambda x: x or "")}


def _target_name(k, x, items):
    if str(x["target_id"]).startswith(NEW):
        return next((y["new"] for y in items if y["target_id"] == x["target_id"] and y["field"] == "name"), "Neues Paket")
    if x["target_table"] == "team_member":
        return k.name_of("person", x["target_id"])
    r = P._row(k, x["target_table"], {"id": x["target_id"]})
    return (r or {}).get("name") or ""


def _text(k, table, f, x):
    if x is None or x == "":
        return ""
    if f in ("deleted", "optional", "joins", "leaves"):
        return "ja" if x else "nein"
    if f.endswith("_cents"):
        return offer.money(x)
    if f.endswith("_on"):
        return offer.day(x)
    return k.name_of("person", x) if f == "responsible_id" else offer.num(x) if isinstance(x, (int, float)) else str(x)


def of_project(k, v):
    """All requests of a project with readable old and new values and what they mean for days, amount and end."""
    pid, out = v["project"]["id"], []
    plan = {a["id"]: a for a in v["packages"]}
    for r in P._rows(k, "SELECT q.* FROM change_request q JOIN contract c ON c.id = q.contract_id WHERE c.projekt_id = ? AND q.deleted IS NULL ORDER BY q.created DESC, q.number DESC", pid):
        L, c = _items(k, r["id"]), P._row(k, "contract", {"id": r["contract_id"]})
        for x in L:
            x["gone"] = False
            if r["status"] == "draft":
                try:
                    x["old"] = _live(k, pid, x)
                except k.Error:
                    x["gone"] = True
            x.update(name=_target_name(k, x, L), label=FIELDS[x["target_table"]][x["field"]], is_new=str(x["target_id"]).startswith(NEW),
                     old_text=_text(k, x["target_table"], x["field"], x["old"]), new_text=_text(k, x["target_table"], x["field"], x["new"]))
        r.update(items=L, decided_by=k.name_of("person", r["decided_by_id"]), contract=c["name"])
        if r["status"] == "accepted":           # what it meant then: the two versions of the agreed plan around it
            B = contracts.baselines(k, c["id"])
            i = next((i for i, b in enumerate(B) if b["change_id"] == r["id"]), None)
            pair = [[{"days": p["days"], "sum": p["cents"] or 0, "ends_on": p["ends_on"], "optional": p["optional"]} for p in B[j]["packages"]] for j in (i - 1, i)] if i else [[], []]
            r["before"], r["after"] = map(_sums, pair)
        else:
            old = _agreed_packages(k, v, c)
            r["before"], r["after"] = _sums(old), _sums(applied(old, L, plan, _rate(k, v, c)))
        out.append(r)
    return out


def blocks(v, r, sender):
    """The request as a document for the client, with the comparison of old and new."""
    B = [["two", [x for x in (v["project"]["kunde"], v["plan"].get("contact")) if x], [x for x in (sender.get("name"), sender.get("company")) if x] + ["Änderungsantrag %d" % r["number"], offer.day(r["sent_on"] or P._today())]],
         ["title", "Änderungsantrag"], ["subtitle", "%s: %s" % (v["project"]["name"], r["title"])]]
    order_number = next((c["order_number"] for c in v["contracts"] if c["id"] == r["contract_id"]), "")
    if order_number:
        B.append(["p", "Auftragsnummer: " + order_number])
    if r["reason"]:
        B += [["h1", "Anlass"], ["p", r["reason"]]]
    rows = []
    for x in r["items"]:
        what = {"deleted": "Entfällt", "joins": "Kommt ins Team", "leaves": "Verlässt das Team"}.get(x["field"])
        rows.append([x["name"], what or x["label"], "" if what else x["old_text"] or ("neu" if x["is_new"] else "–"), "" if what else x["new_text"] or "–"])
    B += [["h1", "Was sich ändert"], ["table", ["Gegenstand", "Angabe", "Bisher", "Neu"], rows, 0, []]]
    a, b = r["before"], r["after"]
    S = [["Personentage", offer.num(a["days"]) or "0", offer.num(b["days"]) or "0", _signed(offer.total([b["days"], -a["days"]]), offer.num)],
         ["Betrag netto", offer.money(a["net_cents"]), offer.money(b["net_cents"]), _signed(b["net_cents"] - a["net_cents"], offer.money)],
         ["Voraussichtliches Ende", offer.day(a["ends_on"]) or "–", offer.day(b["ends_on"]) or "–", ""]]
    B += [["h1", "Auswirkung auf den Auftrag"], ["table", ["", "Bisher", "Neu", "Unterschied"], S, 0, [1, 2, 3]],
          ["p", "Alle übrigen Vereinbarungen gelten unverändert. Die Änderung wird mit der Zustimmung des Auftraggebers wirksam."], ["sign", "Ort, Datum, Auftragnehmer", "Ort, Datum, Auftraggeber"]]
    return B


def _signed(x, show):
    return ("+" if x > 0 else "") + show(x) if x else "keiner"
