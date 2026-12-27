"""Plan and actual of a project in money (from 2.3.0). Pure calculation from project_plan.view: records go in, numbers come out, nothing is stored.
These figures are internal. They appear on the page "Plan und Ist" and in no report."""
import offer

FINISHED = ("done", "approved")


def view(v):
    """Per contract and in total: agreed, worked, billed, paid, and what it will probably be in the end."""
    main, out = (v["main"] or {}).get("id"), []
    for c in v["contracts"]:
        accepted = v["accepted"] if c["main"] else None
        rate = (accepted or {}).get("costs", {}).get("rate") or c["day_cents"]
        agreed = {a["id"]: a for a in (accepted or {}).get("packages") or []}
        by_price = c["kind"] in ("fixed", "packages")
        packs = [a for a in v["packages"] if (a["contract_id"] or main) == c["id"]] + [dict(a, optional=0, planned_days=None, price_cents=None, expenses_cents=0, number=None, starts_on=None, ends_on=None) for a in v["categories"] if (a["contract_id"] or main) == c["id"]]
        rows = []
        for a in packs:
            ids = {a["id"]} | {x["id"] for x in a["children"]}
            E = [t for t in v["entries"] if t["package_id"] in ids]
            if a["optional"] and not E:
                continue
            way = a["billing"] or ("fixed" if by_price else "time")
            plan = agreed[a["id"]]["sum"] if a["id"] in agreed and not agreed[a["id"]].get("optional") else 0 if accepted and a["number"] else offer.price(a, rate)
            days = agreed[a["id"]]["days"] if a["id"] in agreed else a["planned_days"]
            left = 0 if a["status"] in FINISHED or not a["number"] else max(0, a["remaining_days"] if a.get("remaining_days") is not None else offer.total([a["planned_days"], -a["spent_days"]]))
            worked = sum(t["cents"] for t in E if t["billable"])                  # what the hours are worth at the agreed rates
            done = worked if way == "time" else (offer.price(a, rate) if a["price_cents"] is not None or a["id"] not in agreed else plan) if way == "fixed" and a["status"] in FINISHED else 0
            soon = worked + offer.whole(offer._dec(left) * rate) if way == "time" else plan if way == "fixed" else 0
            rows.append({"id": a["id"], "number": a["number"], "name": a["name"], "status": a["status"], "way": way, "plan_days": days or 0, "days": offer.total(t["days"] for t in E), "left_days": left,
                         "plan_cents": plan, "worked_cents": worked, "done_cents": done, "forecast_cents": soon, "late": bool(days) and offer.total([a["spent_days"], left]) > days})
        bills = [r for r in v["invoices"] if r["contract_id"] == c["id"] and r["status"] in ("issued", "paid") and not r["cancels_id"]]
        add = lambda f: sum(r[f] for r in rows)
        side = offer.side(v) if c["main"] else 0
        value = c["net_cents"] if c["net_cents"] is not None else add("plan_cents") or None
        x = {"id": c["id"], "name": c["name"], "kind": c["kind"], "main": c["main"], "parent_id": c["parent_id"], "agreed_cents": value, "rows": rows, "side_cents": side, "plan_days": offer.total(r["plan_days"] for r in rows), "days": offer.total(r["days"] for r in rows),
             "worked_cents": add("worked_cents"), "done_cents": add("done_cents"), "forecast_cents": (value or 0) if c["kind"] == "fixed" else add("forecast_cents") + side, "billed_cents": sum(r["net_cents"] for r in bills),
             "paid_net_cents": sum(r["paid_net_cents"] for r in bills), "draft_cents": sum(r["net_cents"] for r in v["invoices"] if r["contract_id"] == c["id"] and r["status"] == "draft"), "open_cents": sum(r["open_cents"] for r in bills), "late_cents": sum(r["open_cents"] for r in bills if r["state"] == "late")}
        x["unbilled_cents"] = max(0, x["done_cents"] - x["billed_cents"])
        x["over_cents"] = max(0, x["forecast_cents"] - value) if value and c["kind"] != "fixed" else 0
        # a fixed price: what a day brings in the end, compared with the calculated rate
        spent = offer.total(r["days"] + r["left_days"] for r in rows)
        x["day_cents"] = offer.whole(offer._dec(value) / offer._dec(spent)) if by_price and value and spent else None
        x["rate_cents"] = rate
        out.append(x)
    return {"contracts": out, "baselines": sum(len(c["baselines"]) for c in v["contracts"])}
