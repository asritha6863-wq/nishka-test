"""pt.560 — Procurement dashboard: Bills (waiting / approved-unpaid / paid this month + list) and HO → store issues (waiting / issued this
month / by store + list); spend by month split into POs · bills · HO issues."""
from datetime import datetime, timezone

from database import db

LIST_N = 6


def _month_start() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-01")


async def _agg(coll, match: dict) -> dict:
    r = await db[coll].aggregate([{"$match": match}, {"$group": {"_id": None, "n": {"$sum": 1}, "value": {"$sum": {"$ifNull": ["$total_aed", {"$ifNull": ["$est_total", "$total"]}]}}}}]).to_list(1)
    return {"n": r[0]["n"] if r else 0, "value": round(r[0]["value"], 2) if r else 0.0}


async def bills(pr_scope: dict, inv_scope: dict, stages: tuple) -> dict:
    from routes.procurement import _stage_label
    q = {"$and": [pr_scope, {"request_type": "bill"}]}
    inv_q = {"$and": [inv_scope, {"source": "bill_request"}]}
    rows = await db.proc_requisitions.find({"$and": [pr_scope, {"request_type": "bill", "status": {"$nin": ["draft", "cancelled"]}}]},
                                           {"_id": 0, "pr_id": 1, "number": 1, "branch": 1, "status": 1, "est_total": 1, "currency": 1, "est_total_fc": 1, "bill": 1,
                                            "inv_id": 1, "inv_number": 1, "po_id": 1, "po_number": 1, "updated_at": 1}).sort("updated_at", -1).to_list(LIST_N)
    inv_st = {i["inv_id"]: i["status"] async for i in db.proc_invoices.find({"inv_id": {"$in": [r["inv_id"] for r in rows if r.get("inv_id")]}}, {"_id": 0, "inv_id": 1, "status": 1})}
    out = [{"pr_id": r["pr_id"], "number": r["number"], "branch": r.get("branch"), "supplier": (r.get("bill") or {}).get("supplier_name") or "—", "est_total": r.get("est_total"),
            "currency": r.get("currency") or "AED", "amount_fc": r.get("est_total_fc"), "status": r["status"], "stage_label": _stage_label(r["status"]) if r["status"] in stages else "",
            "inv_id": r.get("inv_id"), "inv_number": r.get("inv_number"), "inv_status": inv_st.get(r.get("inv_id")), "po_id": r.get("po_id"), "po_number": r.get("po_number")} for r in rows]
    return {"waiting": await _agg("proc_requisitions", {"$and": [q, {"status": {"$in": list(stages)}}]}),
            "unpaid": await _agg("proc_invoices", {"$and": [inv_q, {"status": "approved"}]}),
            "paid_month": await _agg("proc_invoices", {"$and": [inv_q, {"status": "paid", "paid_at": {"$gte": _month_start()}}]}), "rows": out}


async def issues(pr_scope: dict, stages: tuple) -> dict:
    from routes.procurement import _stage_label
    q = {"$and": [pr_scope, {"request_type": "issue"}]}
    month = _month_start()
    rows = await db.proc_requisitions.find({"$and": [q, {"status": {"$nin": ["draft", "cancelled"]}}]}, {"_id": 0, "pr_id": 1, "number": 1, "branch": 1, "status": 1, "est_total": 1, "lines": 1, "issued_at": 1, "updated_at": 1}
                                           ).sort("updated_at", -1).to_list(LIST_N)
    by_store = await db.proc_requisitions.aggregate([{"$match": {"$and": [q, {"$or": [{"status": {"$in": list(stages)}}, {"status": "issued", "issued_at": {"$gte": month}}]}]}},
                                                     {"$group": {"_id": "$branch", "n": {"$sum": 1}, "value": {"$sum": "$est_total"}}}, {"$sort": {"n": -1}}]).to_list(30)
    return {"waiting": await _agg("proc_requisitions", {"$and": [q, {"status": {"$in": list(stages)}}]}),
            "to_issue": await _agg("proc_requisitions", {"$and": [q, {"status": "pending_issue"}]}),
            "issued_month": await _agg("proc_requisitions", {"$and": [q, {"status": "issued", "issued_at": {"$gte": month}}]}),
            "by_store": [{"branch": b["_id"], "n": b["n"], "value": round(b["value"] or 0, 2)} for b in by_store],
            "rows": [{"pr_id": r["pr_id"], "number": r["number"], "branch": r.get("branch"), "status": r["status"], "stage_label": _stage_label(r["status"]) if r["status"] in stages else "",
                      "est_total": r.get("est_total"), "items": len(r.get("lines") or []), "issued_at": r.get("issued_at")} for r in rows]}


async def spend_split(po_scope: dict, pr_scope: dict) -> list:
    """Last 6 months: [{month, value, po, bill, issue, n}] — bills are the bill POs, HO issues the issued requests (estimate)."""
    per: dict = {}
    async for r in db.proc_purchase_orders.aggregate([{"$match": {"$and": [po_scope, {"status": {"$nin": ["draft", "cancelled"]}}]}},
                                                      {"$group": {"_id": {"m": {"$substr": ["$created_at", 0, 7]}, "bill": {"$eq": ["$is_bill", True]}}, "value": {"$sum": {"$ifNull": ["$total_aed", "$total"]}}, "n": {"$sum": 1}}}]):
        row = per.setdefault(r["_id"]["m"], {"month": r["_id"]["m"], "po": 0.0, "bill": 0.0, "issue": 0.0, "n": 0})
        row["bill" if r["_id"]["bill"] else "po"] += r["value"] or 0
        row["n"] += r["n"]
    async for r in db.proc_requisitions.aggregate([{"$match": {"$and": [pr_scope, {"request_type": "issue", "status": "issued", "issued_at": {"$ne": None}}]}},
                                                   {"$group": {"_id": {"$substr": ["$issued_at", 0, 7]}, "value": {"$sum": "$est_total"}, "n": {"$sum": 1}}}]):
        row = per.setdefault(r["_id"], {"month": r["_id"], "po": 0.0, "bill": 0.0, "issue": 0.0, "n": 0})
        row["issue"] += r["value"] or 0
        row["n"] += r["n"]
    rows = sorted(per.values(), key=lambda x: x["month"])[-6:]
    return [{**x, "po": round(x["po"], 2), "bill": round(x["bill"], 2), "issue": round(x["issue"], 2), "value": round(x["po"] + x["bill"] + x["issue"], 2)} for x in rows]
