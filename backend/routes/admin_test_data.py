"""pt.331 — SuperAdmin-only test-data reset for Helpdesk + Procurement. Keeps the chosen tickets / requisitions (and whatever is
linked to them), wipes every other transactional record, sets the number counters back to the highest kept number. Settings,
catalogue, suppliers, routing, overheads and reorder holds are never touched. Dry-run shows exactly what would go."""
import asyncio
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import _ddmm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin/test-data", tags=["Admin"])
RESET_LOG = "test_data_resets"
HELPDESK_JOB_REFS = ["helpdesk_digest", "helpdesk_scorecard", "pm_register"]
PROC_AUDIT_TYPES = ["requisition", "purchase_order", "grn", "invoice", "quotation", "file"]
COUNTER_KEY = re.compile(r"^(TKT|PR|PO|GRN|SINV)-(\d{4})$")


async def _gate(request: Request) -> dict:
    from helpers.session_auth import current_actor
    from helpers.permissions import is_full_access
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not is_full_access(str(actor.get("employee_id") or ""), actor.get("role") or ""):
        raise HTTPException(status_code=403, detail="Only SuperAdmin can reset test data")
    return actor


def _num(s: Optional[str]) -> int:
    try:
        return int(str(s or "").rsplit("-", 1)[-1])
    except ValueError:
        return 0


async def inventory() -> dict:
    tickets, prs = [], []
    async for t in db.tickets.find({}, {"_id": 0, "ticket_id": 1, "title": 1, "store_name": 1, "store_id": 1, "status": 1, "created_by_name": 1, "created_at": 1, "linked_pr": 1, "setup_for_pr": 1, "restored": 1, "type_code": 1}).sort("created_at", 1):
        tickets.append({"ticket_id": t["ticket_id"], "title": t.get("title") or "", "store": t.get("store_name") or t.get("store_id") or "", "status": t.get("status"), "by": t.get("created_by_name") or "",
                        "created_ddmm": _ddmm(t.get("created_at")), "linked_pr": (t.get("linked_pr") or {}).get("number") or (t.get("setup_for_pr") or {}).get("number") or "", "type_code": t.get("type_code"),
                        "keep_default": bool(t.get("restored"))})
    restored = {t["ticket_id"] for t in tickets if t["keep_default"]}
    async for p in db.proc_requisitions.find({}, {"_id": 0, "pr_id": 1, "number": 1, "status": 1, "requested_by": 1, "branch": 1, "created_at": 1, "lines.description": 1, "est_total": 1, "ticket_number": 1, "ticket_id": 1, "setup_tickets.ticket_id": 1}).sort("created_at", 1):
        first = ((p.get("lines") or [{}])[0] or {}).get("description") or ""
        prs.append({"pr_id": p["pr_id"], "number": p.get("number"), "title": first, "status": p.get("status"), "by": (p.get("requested_by") or {}).get("name") or "", "branch": p.get("branch") or "",
                    "created_ddmm": _ddmm(p.get("created_at")), "est_total": p.get("est_total"), "ticket": p.get("ticket_number") or p.get("ticket_id") or "",
                    "setup_tickets": [s.get("ticket_id") for s in (p.get("setup_tickets") or [])], "keep_default": (p.get("ticket_number") or p.get("ticket_id")) in restored})
    for t in tickets:  # a ticket linked to a default-kept PR is kept too
        if not t["keep_default"] and t["linked_pr"] and any(p["keep_default"] and p["number"] == t["linked_pr"] for p in prs):
            t["keep_default"] = True
    colls = ("tickets", "ticket_activity", "ticket_comments", "ticket_escalation_log", "ticket_handovers", "ticket_trend_alerts", "pm_repeat_alerts", "proc_requisitions", "proc_purchase_orders", "proc_quotations", "proc_grns", "proc_invoices", "proc_stock_movements", "proc_files", "proc_audit", "proc_notify_log", "proc_aging_log", "proc_delivery_log", "proc_po_nudge_log", "proc_digest_log", "proc_short_links")
    counts = dict(zip(colls, await asyncio.gather(*[db[c].count_documents({}) for c in colls])))
    counts["notifications_helpdesk"] = await db.notifications.count_documents({"$or": [{"reference_type": "ticket"}, {"reference_type": {"$in": HELPDESK_JOB_REFS}}]})
    counts["notifications_procurement"] = await db.notifications.count_documents({"notification_type": {"$regex": "^proc_"}})
    counts["whatsapp_send_log"] = await db.whatsapp_send_log.count_documents({"$or": [{"ticket_id": {"$nin": [None, ""]}}, {"pr_id": {"$nin": [None, ""]}}]})
    last = await db[RESET_LOG].find_one({}, {"_id": 0}, sort=[("at", -1)])
    return {"tickets": tickets, "requisitions": prs, "counts": counts, "last_reset": last,
            "counters": {"tickets": [c async for c in db.ticket_counters.find({}, {"_id": 0})], "procurement": [c async for c in db.proc_counters.find({}, {"_id": 0})]}}


class ResetIn(BaseModel):
    keep_ticket_ids: List[str] = []
    keep_pr_ids: List[str] = []     # pr_id or number
    dry_run: bool = True
    confirm: Optional[str] = ""


async def _resolve_keep(body: ResetIn) -> tuple:
    """Kept tickets ∪ their linked PRs; kept PRs ∪ their tickets / setup tickets (closure in both directions)."""
    tids, prs = {str(x) for x in body.keep_ticket_ids if x}, set()
    for x in body.keep_pr_ids:
        p = await db.proc_requisitions.find_one({"$or": [{"pr_id": str(x)}, {"number": str(x)}]}, {"_id": 0, "pr_id": 1})
        if p:
            prs.add(p["pr_id"])
    for _ in range(2):
        async for t in db.tickets.find({"ticket_id": {"$in": list(tids)}}, {"_id": 0, "linked_pr.pr_id": 1, "setup_for_pr.pr_id": 1}):
            for k in ("linked_pr", "setup_for_pr"):
                if (t.get(k) or {}).get("pr_id"):
                    prs.add(str(t[k]["pr_id"]))
        async for p in db.proc_requisitions.find({"pr_id": {"$in": list(prs)}}, {"_id": 0, "ticket_id": 1, "ticket_number": 1, "setup_tickets.ticket_id": 1}):
            for k in ("ticket_id", "ticket_number"):
                if p.get(k):
                    tids.add(str(p[k]))
            tids.update(str(s.get("ticket_id")) for s in (p.get("setup_tickets") or []) if s.get("ticket_id"))
        async for t in db.tickets.find({"$or": [{"linked_pr.pr_id": {"$in": list(prs)}}, {"setup_for_pr.pr_id": {"$in": list(prs)}}]}, {"_id": 0, "ticket_id": 1}):
            tids.add(t["ticket_id"])
    return sorted(tids), sorted(prs)


async def plan(keep_tids: list, keep_prs: list) -> list:
    """[(collection, filter, label)] — everything that goes."""
    keep_pos = [p["po_id"] async for p in db.proc_purchase_orders.find({"pr_id": {"$in": keep_prs}}, {"_id": 0, "po_id": 1})]
    gone_pos = [p["po_id"] async for p in db.proc_purchase_orders.find({"po_id": {"$nin": keep_pos}}, {"_id": 0, "po_id": 1})]
    gone_grns = [g["grn_id"] async for g in db.proc_grns.find({"po_id": {"$in": gone_pos}}, {"_id": 0, "grn_id": 1})]
    keep_numbers = [p["number"] async for p in db.proc_requisitions.find({"pr_id": {"$in": keep_prs}}, {"_id": 0, "number": 1})]
    keep_entities = keep_prs + keep_pos + keep_numbers
    steps = [
        ("tickets", {"ticket_id": {"$nin": keep_tids}}, "Helpdesk tickets"),
        ("ticket_activity", {"ticket_id": {"$nin": keep_tids}}, "Ticket activity"),
        ("ticket_comments", {"ticket_id": {"$nin": keep_tids}}, "Ticket comments"),
        ("ticket_escalation_log", {"ticket_id": {"$nin": keep_tids}}, "Escalation / job logs"),
        ("ticket_handovers", {"ticket_id": {"$nin": keep_tids}}, "Sealed hand-overs"),
        ("ticket_trend_alerts", {}, "Repeat-issue alerts"),
        ("pm_repeat_alerts", {"trigger_ticket": {"$nin": keep_tids}}, "Repeat-cashier alerts"),
        ("notifications", {"$or": [{"reference_type": "ticket", "reference_id": {"$nin": keep_tids}}, {"reference_type": {"$in": HELPDESK_JOB_REFS}}]}, "Helpdesk in-app notifications"),
        ("proc_requisitions", {"pr_id": {"$nin": keep_prs}}, "Requisitions"),
        ("proc_purchase_orders", {"po_id": {"$in": gone_pos}}, "Purchase orders"),
        ("proc_quotations", {"pr_id": {"$nin": keep_prs}}, "Quotations"),
        ("proc_grns", {"grn_id": {"$in": gone_grns}}, "Goods receipts"),
        ("proc_invoices", {"po_id": {"$in": gone_pos}}, "Supplier invoices"),
        ("proc_stock_movements", {"ref_id": {"$in": gone_grns}}, "Stock movements (from deleted GRNs)"),
        ("proc_files", {"pr_id": {"$nin": keep_prs}}, "Attachments (metadata)"),
        ("proc_audit", {"entity_type": {"$in": PROC_AUDIT_TYPES}, "entity_id": {"$nin": keep_entities}}, "Procurement audit trail"),
        ("proc_notify_log", {"pr_id": {"$nin": keep_prs}}, "Procurement notify log"),
        ("proc_aging_log", {"pr_id": {"$nin": keep_prs}}, "Approval-aging log"),
        ("proc_delivery_log", {"pr_id": {"$nin": keep_prs}}, "Delivery-alert log"),
        ("proc_po_nudge_log", {"pr_id": {"$nin": keep_prs}}, "PO-nudge log"),
        ("proc_digest_log", {}, "Monday overstock digest log"),
        ("proc_short_links", {}, "WhatsApp short links"),
        ("notifications", {"notification_type": {"$regex": "^proc_"}, "reference_id": {"$nin": keep_prs + keep_numbers}}, "Procurement in-app notifications"),
        ("whatsapp_send_log", {"$or": [{"ticket_id": {"$nin": [None, "", *keep_tids]}}, {"pr_id": {"$nin": [None, "", *keep_prs]}}]}, "WhatsApp send log (tickets / PRs)"),
    ]
    return steps


async def _counter_targets(keep_tids: list, keep_prs: list) -> list:
    """Each TKT/PR/PO/GRN/SINV-<year> counter → highest kept number of that year."""
    out = []
    keep_pos = [p["po_id"] async for p in db.proc_purchase_orders.find({"pr_id": {"$in": keep_prs}}, {"_id": 0, "po_id": 1})]
    numbers = {"TKT": keep_tids,
               "PR": [p["number"] async for p in db.proc_requisitions.find({"pr_id": {"$in": keep_prs}}, {"_id": 0, "number": 1})],
               "PO": [p["number"] async for p in db.proc_purchase_orders.find({"po_id": {"$in": keep_pos}}, {"_id": 0, "number": 1})],
               "GRN": [g["number"] async for g in db.proc_grns.find({"po_id": {"$in": keep_pos}}, {"_id": 0, "number": 1})],
               "SINV": [i["number"] async for i in db.proc_invoices.find({"po_id": {"$in": keep_pos}}, {"_id": 0, "number": 1})]}
    for coll in ("ticket_counters", "proc_counters"):
        async for c in db[coll].find({}, {"_id": 0}):
            m = COUNTER_KEY.match(str(c.get("key") or ""))
            if not m:
                continue
            prefix, year = m.group(1), m.group(2)
            hi = max([_num(n) for n in numbers[prefix] if str(n or "").startswith(f"{prefix}-{year}-")] or [0])
            out.append({"collection": coll, "key": c["key"], "from": int(c.get("seq") or 0), "to": hi})
    return out


@router.get("/inventory")
async def get_inventory(request: Request):
    await _gate(request)
    return await inventory()


@router.post("/reset")
async def reset(body: ResetIn, request: Request):
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586 — it wiped every ticket / procurement request except the kept ones
    actor = await _gate(request)
    if not body.dry_run and (body.confirm or "").strip() != "RESET":
        raise HTTPException(status_code=400, detail="Type RESET to confirm")
    keep_tids, keep_prs = await _resolve_keep(body)
    steps = await plan(keep_tids, keep_prs)
    counters = await _counter_targets(keep_tids, keep_prs)
    now = datetime.now(timezone.utc)
    counts = await asyncio.gather(*[db[coll].count_documents(flt) for coll, flt, _ in steps])
    rows = []
    for (coll, flt, label), n in zip(steps, counts):
        if not body.dry_run and n:
            await db[coll].delete_many(flt)
        rows.append({"collection": coll, "label": label, "count": n})
    if not body.dry_run:
        for c in counters:
            await db[c["collection"]].update_one({"key": c["key"]}, {"$set": {"seq": c["to"]}})
    kept_prs = [{"pr_id": p["pr_id"], "number": p.get("number")} async for p in db.proc_requisitions.find({"pr_id": {"$in": keep_prs}}, {"_id": 0, "pr_id": 1, "number": 1})]
    total = sum(r["count"] for r in rows)
    result = {"dry_run": body.dry_run, "at": now.isoformat(), "at_ddmm": _ddmm(now), "by": str(actor.get("employee_id") or ""), "by_name": actor.get("name") or "", "kept_tickets": keep_tids, "kept_requisitions": kept_prs,
              "rows": rows, "total": total, "counters": counters}
    if not body.dry_run:
        await db[RESET_LOG].insert_one(dict(result))
        kept_txt = ", ".join(p["number"] or p["pr_id"] for p in kept_prs) or "none"
        ctr_txt = ", ".join(f"{c['key']} {c['from']}→{c['to']}" for c in counters)
        await db.audit_log.insert_one({"employee_id": str(actor.get("employee_id") or ""), "action": "test_data_reset", "timestamp": now.isoformat(),
                                       "details": f"Helpdesk + Procurement test data reset: {total} records removed; kept tickets {', '.join(keep_tids) or 'none'}; kept PRs {kept_txt}; counters {ctr_txt}"})
        logger.warning("[test-data-reset] by %s — %s records removed, kept %s / %s", actor.get("employee_id"), total, keep_tids, [p["number"] for p in kept_prs])
    result.pop("_id", None)
    return result
