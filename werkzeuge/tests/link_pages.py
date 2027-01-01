"""What the pages of work/place show about clients, projects and people, as one JSON file. Helper of linktest.py and the comparison of two versions.

    python link_pages.py <program> <vault> <data> <out.json>

<program> is the folder of any version, so the same vault can be shown by two versions. The app writes into the vault, so always pass a copy. No network, no AI.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

code, vault, data, out = (Path(a).resolve() for a in sys.argv[1:5])
if not (vault.parent / "copy.txt").exists():
    sys.exit("Nur mit einer Kopie (neben dem Ordner muss copy.txt liegen): %s" % vault)
os.environ.update(BRIEFING_DATA=str(data), WORKPLACE_DATA=str(data), **{k: "http://127.0.0.1:9" for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")})
sys.dont_write_bytecode = True
sys.path.insert(0, str(code))
os.chdir(code)
import cockpit as c  # noqa: E402
import hinweis  # noqa: E402
import server  # noqa: E402
import unterwegs  # noqa: E402
import workplace  # noqa: E402

server.ui_refresh_soon = lambda *a, **k: None
ui = server.build_ui()
server._ui["data"] = ui
cfg = server.load_cfg()
ix, today, now = c.LAST["ix"], dt.date.today(), dt.datetime.now()
day = lambda x: str((x.get("date") if isinstance(x, dict) else x) or "")[:10]
lines = lambda x: x if isinstance(x, list) else [x] if x else []
errors = []


def attempt(what, f, other):
    try:
        return f()
    except Exception as ex:
        errors.append("%s: %s" % (what, type(ex).__name__))
        return other


still = {x["k"][6:]: x for x in hinweis.kandidaten(ui, today) if x["k"].startswith("still:")} if hasattr(hinweis, "kandidaten") else {}
phone_clients = {x["name"]: x for x in unterwegs._kunden(ui, now, {})}
phone_people = {x["name"]: x for x in server.uw_personen(cfg, ui) or []}
orgs = {o["name"]: {"last": {"Kontakte": day(o["letzter"])}} for o in ix.orgs()}
for o in ix.orgs():             # the page under „Kontakte › Organisationen“, which the browser gets as JSON
    v = attempt("Organisationsseite", lambda: json.loads(json.dumps(ix.org_view(o["rel"]))), None)
    if v:
        orgs[o["name"]]["last"]["Organisationsseite"] = day(v["letzter"])
for k in ui["kunden"]:
    o = orgs.setdefault(k["name"], {"last": {}})
    pages = o["last"]
    if "last" in k:
        pages["Kundenseite"] = day(k["last"])
    if k["name"] in phone_clients:
        n = phone_clients[k["name"]]["tage"]
        pages["Handy"] = (today - dt.timedelta(days=n)).isoformat() if n is not None else ""
    o.update(client=True, projects=list(k["projects"]), sections=[{"path": n["path"], "h": s["h"], "p": s["p"] + s["a"] + s["t"]} for n in k["notes"] for s in n["secs"]], talks=[t["path"] for t in k["talks"]],
             people=[{"name": p["name"], "other": bool(p.get("other")), "last": day(p["last"])} for p in k["people"] if p.get("src") != "vorschlag"], tags=list(k.get("tag_hints", k["tags"])),
             phone_people=(phone_clients.get(k["name"]) or {}).get("personen"), quiet=k["name"] in still)
projects = {}
for p in workplace.projects():
    v = attempt("Projektseite", lambda: workplace.view(vault, cfg, p["name"], ui, "", cfg.get("self_names") or []), None)
    if v:
        projects[p["name"]] = {"client": p.get("kunde") or "", "group": p.get("group"), "sections": [{"path": s["path"], "h": s["h"], "p": s["p"]} for s in v["secs"]],
                               "talks": [n["rel"] for n in v["notes"] if n["kind"] == "gespraech"], "people": [x["name"] for x in v["people"]], "tags": p.get("tags") or [],
                               "tasks": {"Projektseite": sorted([t["text"] for t in v["todos"]] + [t["text"] for t in v["zus"]]),
                                         "Board und Zusagen": sorted({t["tid"]: t["text"] for t in ui["boardT"] + (ui.get("zusall") or []) if t.get("project") == p["name"]}.values())}}
people = {}
for p in ix.people():
    v = attempt("Kontaktkarte", lambda: server.person_view(cfg, p["name"]), None)
    if v:
        people[p["name"]] = {"last": {"Kontakte": day(p["letzter"]), "Kontaktkarte": day(v["letzter"])}, "sections": [{"path": s["daily"], "h": s["h"], "p": lines(s["text"])} for s in v["abschnitte"]],
                             "talks": [n["rel"] for n in v["notizen"]], "projects": [x["name"] for x in v["projekte_info"]]}
        if p["name"] in phone_people:
            people[p["name"]]["last"]["Handy"] = day(phone_people[p["name"]].get("letzter"))
json.dump({"version": (code / "version.txt").read_text(encoding="utf-8").strip(), "today": today.isoformat(), "errors": errors, "orgs": orgs, "projects": projects, "people": people},
          open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
