"""Small pieces that several modules of the projects share: ids, minutes and days, names of strands, the line of a task in its note.

The tables themselves stand in schema.py. The functions take an open database connection and never import kern.
"""
import datetime as dt
import json
import re
import unicodedata
import uuid

MINUTES_PER_DAY = 480

# Values of the main contract under the names the offer uses: name in the offer → column of the contract
MOVED = {"contract_type": "legal_form", "expenses_cents": "expenses_cents", "cap_cents": "cap_cents", "vat_percent": "vat_percent", "order_number": "order_number", "funding_code": "funding_code",
         "offer_number": "offer_number", "offer_date": "offer_date", "offer_valid_until": "offer_valid_until", "offer_hide": "offer_hide", "offer_template": "offer_template"}
# The type of billing and the daily rate need more than a new name, see contracts.py
MOVED_ALL = tuple(MOVED) + ("billing_type", "day_rate_cents")
EMPTY = {"contract_type": "service", "billing_type": "effort", "vat_percent": 19}
MAIN_CONTRACT = "Hauptauftrag"


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def new_id(prefix):
    return "%s-%s" % (prefix, uuid.uuid4().hex[:8])


def fold(s):
    """Names are compared like this: no difference between upper and lower case, umlauts included. On the Mac an „ü“ may be u and two dots."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(s or ""))).strip().casefold()


def fold_name(s):
    """Two names that differ only in case, spaces or punctuation are the same strand."""
    return re.sub(r"[\W_]+", " ", str(s or "").casefold()).strip()


def minutes_of(days, per_day=MINUTES_PER_DAY):
    return max(1, int(round(float(days or 0) * per_day)))


def days_of(minutes, per_day=MINUTES_PER_DAY):
    d = round((minutes or 0) / per_day, 4)
    return int(d) if d == int(d) else d


def strand_id(db, pid, name):
    """(id of the strand with this name, was it created now?)"""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:120]
    if len(name) < 2:
        return None, 0
    for r in db.execute("SELECT id, name FROM strand WHERE projekt_id = ? AND deleted IS NULL", (pid,)):
        if fold_name(r["name"]) == fold_name(name):
            return r["id"], 0
    sid = new_id("str")
    pos = (db.execute("SELECT max(position) FROM strand WHERE projekt_id = ? AND deleted IS NULL", (pid,)).fetchone()[0] or 0) + 1
    db.execute("INSERT INTO strand (id, projekt_id, position, name, created, changed) VALUES (?, ?, ?, ?, ?, ?)", (sid, pid, pos, name, _now(), _now()))
    return sid, 1


# ------------------------------------------------------------------ tasks: the line in the note and the record
def merge_task(record, line, of_project):
    """Compare the line of a task with its record, field by field. line: {"text", "frist", "status"} as the note says now.
    Only the note changed since the last comparison: the new value counts. Only the record changed, or both differently: the record
    stays and "conflict" keeps what the note says, until somebody decides. Tasks without a project follow their note, as before."""
    seen = {"note_text": line["text"], "note_due": line["frist"], "note_status": line["status"]}
    fields = (("text", "note_text"), ("frist", "note_due"), ("status", "note_status"))
    if record is None or not of_project or record["status"] not in ("offen", "erledigt") or all(record[n] is None for _, n in fields):
        return dict(line, conflict=None, **seen)
    out, open_ = {}, {}
    for f, n in fields:
        now, last, mine = line[f], record[n], record[f]
        if now == mine or (now != last and mine == last):
            out[f] = now
        else:
            out[f], open_[f] = mine, now
    if open_:                       # keep the old comparison for the fields in question, otherwise the case would vanish at the next look
        seen.update({n: record[n] for f, n in fields if f in open_})
    return dict(out, conflict=json.dumps(open_, ensure_ascii=False, sort_keys=True) if open_ else None, **seen)
