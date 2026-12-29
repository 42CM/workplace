"""Evidence, declarations, guarantees and insurances (from 2.3.0). They belong to the own company, carry a validity and a file, and one
record can serve several contracts, so a renewed certificate is entered once."""
import datetime as dt

import project_plan as P
import project_basics as basics

KINDS = {"evidence": "Nachweis", "declaration": "Erklärung", "guarantee": "Bürgschaft", "insurance": "Versicherung"}
SOON = 60               # days before the end from which the app gives notice
FIELDS = {"name": "line", "kind": "choice:evidence|declaration|guarantee|insurance", "organisation_id": "organisation", "issued_on": "date", "valid_until": "date", "amount_cents": "num", "file_path": "line", "note": "text"}
P.TABLES.setdefault("evidence", {f: x for f, x in FIELDS.items() if f != "file_path"})         # the path stands in document


def state(r, today):
    """valid, soon (ends within 60 days), expired, or open without an end."""
    if not r["valid_until"]:
        return "open"
    if r["valid_until"] < today:
        return "expired"
    return "soon" if r["valid_until"] <= (dt.date.fromisoformat(today) + dt.timedelta(days=SOON)).isoformat() else "valid"


def _full(k, r, today):
    r.update(state=state(r, today), file_path=k.path_of(r["document_id"]), organisation=k.name_of("organisation", r["organisation_id"]) or "")
    r["uses"] = P._rows(k, "SELECT u.contract_id, u.required, c.name AS contract, p.name AS project FROM evidence_use u JOIN contract c ON c.id = u.contract_id JOIN projekt p ON p.id = c.projekt_id WHERE u.evidence_id = ? AND c.deleted IS NULL AND p.geloescht IS NULL ORDER BY p.name", r["id"])
    return r


def overview(k, today=None):
    today = today or P._today()
    L = [_full(k, r, today) for r in P._rows(k, "SELECT * FROM evidence WHERE deleted IS NULL ORDER BY valid_until IS NULL, valid_until, name COLLATE NOCASE")]
    return {"evidence": L, "expired": sum(r["state"] == "expired" for r in L), "soon": sum(r["state"] == "soon" for r in L)}


def of_project(k, pid, today=None):
    """Everything that exists, with a mark which contracts of this project use it."""
    mine = {c["id"] for c in P._rows(k, "SELECT id FROM contract WHERE projekt_id = ? AND deleted IS NULL", pid)}
    L = overview(k, today)["evidence"]
    for r in L:
        r["here"] = [u["contract_id"] for u in r["uses"] if u["contract_id"] in mine]
    return L


def save(k, data, rid=""):
    data = {f: x for f, x in data.items() if f in FIELDS}
    with k.lock, k._tx():
        path = P._line(data.pop("file_path")) if "file_path" in data else None
        v, e = P._check(k, None, "evidence", data), P._Edit(k)
        if path is not None:
            v["document_id"] = k.document(path)
        old = P._row(k, "evidence", {"id": rid}) if rid else None
        if rid and (not old or old["deleted"]):
            raise k.Error("Nachweis nicht gefunden. Bitte neu laden.")
        new = dict(old or {}, **v)
        if len(new.get("name") or "") < 2:
            raise k.Error("Bitte einen Namen eintragen.")
        if new.get("issued_on") and new.get("valid_until") and new["valid_until"] < new["issued_on"]:
            raise k.Error("Das Ende liegt vor dem Beginn.")
        rid = rid or basics.new_id("evi")
        e.put("evidence", {"id": rid}, v)
        e.log(rid, "geändert" if old else "angelegt", "Nachweis %s: %s" % ("geändert" if old else "angelegt", new["name"]))
    return rid


def remove(k, rid):
    with k.lock, k._tx():
        r, e = P._row(k, "evidence", {"id": rid}), P._Edit(k)
        if not r or r["deleted"]:
            raise k.Error("Nachweis nicht gefunden. Bitte neu laden.")
        P._release(k, e, "evidence", rid)
        e.put("evidence", {"id": rid}, {"deleted": P._now()})
        e.log(rid, "gelöscht", "Nachweis gelöscht: %s. Die Datei bleibt." % r["name"])
        return k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]          # Eintrag für „Rückgängig“, er gehört zu keinem Projekt


def use(k, project, rid, contract, on=True):
    """Attach to a contract or take away again."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        r, c, e = P._row(k, "evidence", {"id": rid}), P._row(k, "contract", {"id": contract}), P._Edit(k)
        if not r or r["deleted"] or not c or c["deleted"] or c["projekt_id"] != pid:
            raise k.Error("Nachweis nicht gefunden. Bitte neu laden.")
        e.put("evidence_use", {"evidence_id": rid, "contract_id": contract}, {"required": 1} if on else None)
        e.log(pid, "geändert", "Nachweis %s: %s" % ("gehört zum Auftrag" if on else "gehört nicht mehr zum Auftrag", r["name"]))
