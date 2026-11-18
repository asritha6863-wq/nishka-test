"""pt.530 — Nishka AI (app + WhatsApp): helpdesk tickets, procurement stages and the 'sale for today' report.
Tickets: HR / IT / Super Admin / 007 / top management see every ticket, everyone else the same tickets they see in the app.
Procurement: only people with Procurement access (Permission Center) — and only the requests the Procurement screens show them.
Sale for today: sales are uploaded the next morning, so 'today' = yesterday's full report + the featured collection (sale details only)."""
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from database import db
from helpers.branch_scope import normalize_branch
from helpers.permissions import is_full_access, verify_permission

OPEN_TICKET = ("open", "pending_approval", "approved", "assigned", "in_progress", "waiting_user", "pending_confirmation",
               "pending_procurement", "ready_for_collection", "escalated")
TICKET_ALL_ROLES = {"superadmin", "hr", "it", "coo", "md", "chairman"}
_TKT = re.compile(r"\bTKT[-\s]?(\d{4})[-\s]?(\d{1,5})\b", re.I)
_PRPO = re.compile(r"\b(PR|PO)[-\s]?(\d{4})[-\s]?(\d{1,4})\b", re.I)


def _dt(v) -> Optional[datetime]:
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(v, datetime):
        return None
    return v if v.tzinfo else v.replace(tzinfo=timezone.utc)


def _days(v) -> Optional[float]:
    d = _dt(v)
    return round((datetime.now(timezone.utc) - d).total_seconds() / 86400, 1) if d else None


def _ddmm(v) -> Optional[str]:
    d = _dt(v)
    return (d + timedelta(hours=4)).strftime("%d/%m/%Y") if d else None


def _me(spec: Dict[str, Any]) -> bool:
    return str(spec.get("employee") or "").strip().lower() in ("me", "my", "mine", "myself")


# ── helpdesk tickets ─────────────────────────────────────────────────
async def tickets_data(spec: Dict[str, Any], u: Dict[str, Any], question: str) -> Dict[str, Any]:
    from routes.tickets import TICKET_STATUSES, _build_visibility_query
    eid, role = str(u.get("employee_id") or ""), str(u.get("role") or "").lower()
    see_all = is_full_access(eid, role) or bool(u.get("is_admin")) or role in TICKET_ALL_ROLES
    scope = {} if see_all else await _build_visibility_query(eid)
    label = lambda s: (TICKET_STATUSES.get(s) or {}).get("label", s)  # noqa: E731

    def _row(t: dict) -> dict:
        waiting = t.get("pending_approval_by_name") if t.get("status") == "pending_approval" else t.get("assigned_to_name")
        return {"ticket": t.get("ticket_id"), "title": (t.get("title") or "")[:90], "store": t.get("store_name") or t.get("store_id"),
                "status": label(t.get("status")), "priority": t.get("priority"), "with": waiting, "raised_by": t.get("created_by_name"),
                "for": (t.get("for_employee") or {}).get("name") if isinstance(t.get("for_employee"), dict) else None,
                "raised_on": _ddmm(t.get("created_at")), "age_days": _days(t.get("created_at")), "sla_breached": bool(t.get("sla_breached")),
                "emergency": bool(t.get("emergency")), "escalation_level": t.get("escalation_level")}

    m = _TKT.search(question or "") or _TKT.search(str((spec.get("filters") or {}).get("ticket") or "") if isinstance(spec.get("filters"), dict) else "")
    if m:
        tid = f"TKT-{m.group(1)}-{int(m.group(2)):05d}"
        q = {"ticket_id": tid}
        t = await db.tickets.find_one({"$and": [q, scope]} if scope else q, {"_id": 0})
        if not t:
            return {"intent": "helpdesk_tickets", "ticket": tid, "error": f"{tid} was not found among the tickets you can see."}
        r = _row(t)
        r.update({"description": (t.get("description") or "")[:400], "resolution_notes": t.get("resolution_notes"), "resolved_on": _ddmm(t.get("resolved_at")),
                  "category": t.get("category"), "department": t.get("routed_to_department")})
        return {"intent": "helpdesk_tickets", "ticket_detail": r}
    match: Dict[str, Any] = {"status": {"$in": list(OPEN_TICKET)}}
    if spec.get("branch"):
        match["store_id"] = normalize_branch(spec["branch"])
    if _me(spec):
        match["$or"] = [{"created_by": eid}, {"for_employee.employee_id": eid}, {"assigned_to": eid}, {"pending_approval_by": eid}]
    q = {"$and": [match, scope]} if scope else match
    by_status: Dict[str, int] = {}
    async for g in db.tickets.aggregate([{"$match": q}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
        by_status[label(g["_id"])] = g["n"]
    rows = [_row(t) async for t in db.tickets.find(q, {"_id": 0}).sort("created_at", 1).limit(20)]
    out = {"intent": "helpdesk_tickets", "scope": "every ticket" if see_all else "the tickets you can see in the app (yours, your store's / team's)",
           "branch": match.get("store_id") or "all stores", "only_mine": _me(spec), "open_total": sum(by_status.values()), "by_status": by_status,
           "sla_breached": sum(1 for r in rows if r["sla_breached"]), "rows": rows, "oldest_first": True}
    if not rows:
        out["note"] = "No open tickets."
    return out


# ── procurement stages ───────────────────────────────────────────────
async def procurement_data(spec: Dict[str, Any], u: Dict[str, Any], question: str) -> Dict[str, Any]:
    eid = str(u.get("employee_id") or "")
    if not await verify_permission(eid, "procurement", "view"):
        return {"intent": "procurement_status", "error": "Procurement stages are shared only with people who have Procurement access — ask your admin if you need it."}
    from routes import procurement as P
    from routes import procurement_alerts as alerts
    actor, settings, caps = await P.scoped_actor({k: u.get(k) for k in ("employee_id", "name", "role", "is_admin", "branch_id")})
    scope = await P._visible_scope(actor, caps)
    heads = await alerts.branch_heads()

    async def _row(pr: dict) -> dict:
        waiting = [x.get("name") for x in await alerts.stage_approvers(pr["status"], settings, pr)][:3] if pr.get("status") in P.PR_STAGES else []
        lines = " · ".join(f"{ln.get('description') or ''}{' ×' + str(int(ln['qty'])) if ln.get('qty') and float(ln['qty']) != 1 else ''}" for ln in (pr.get("lines") or [])[:3])
        ag = alerts.aging_info(pr, settings)
        return {"number": pr.get("number"), "store": pr.get("branch"), "type": P.TYPE_LABELS.get(pr.get("request_type") or "purchase", "Purchase"),
                "items": (lines or pr.get("justification") or "")[:120], "stage": P._pr_status_label(pr), "waiting_on": waiting,
                "days_at_stage": ag.get("aging_days") if pr.get("status") in P.PR_STAGES else None, "raised_by": (pr.get("requested_by") or {}).get("name"),
                "raised_on": _ddmm(pr.get("created_at")), "po_number": pr.get("po_number"), "needed_by": pr.get("needed_by"),
                "waiting_on_you": P._can_act(pr, caps, actor, heads, own=True)}

    m = _PRPO.search(question or "")
    if m:
        num = f"{m.group(1).upper()}-{m.group(2)}-{int(m.group(3)):04d}"
        key = {"number": num} if num.startswith("PR") else {"po_number": num}
        pr = await db.proc_requisitions.find_one({"$and": [key, scope]} if scope else key, {"_id": 0, "history": 0})
        po = await db.proc_purchase_orders.find_one({"number": num}, {"_id": 0, "number": 1, "status": 1, "supplier": 1, "total": 1, "total_aed": 1, "currency": 1, "issued_at": 1, "pr_number": 1}) if num.startswith("PO") else None
        if po and not pr and po.get("pr_number"):
            k2 = {"number": po["pr_number"]}
            pr = await db.proc_requisitions.find_one({"$and": [k2, scope]} if scope else k2, {"_id": 0, "history": 0})
        if not pr:
            return {"intent": "procurement_status", "number": num, "error": f"{num} was not found among the requests you can see."}
        r = await _row(pr)
        if po:
            r["purchase_order"] = {"number": po.get("number"), "status": po.get("status"), "supplier": (po.get("supplier") or {}).get("name"), "total_aed": po.get("total_aed") if po.get("total_aed") is not None else po.get("total"), "currency": po.get("currency") or "AED", "total": po.get("total"), "issued_on": _ddmm(po.get("issued_at"))}
        return {"intent": "procurement_status", "request_detail": r}
    open_states = [*P.PR_STAGES, "approved", "po_created", "goods_received", "invoice_submitted"]
    match: Dict[str, Any] = {"status": {"$in": open_states}}
    if spec.get("branch"):
        match["branch"] = normalize_branch(spec["branch"])
    if _me(spec):
        match["$or"] = [{"requested_by.employee_id": eid}, {"for_employee.employee_id": eid}]
    q = {"$and": [match, scope]} if scope else match
    prs = await db.proc_requisitions.find(q, {"_id": 0, "history": 0}).sort("created_at", 1).to_list(300)
    by_stage: Dict[str, int] = {}
    for pr in prs:
        lbl = P._pr_status_label(pr)
        by_stage[lbl] = by_stage.get(lbl, 0) + 1
    rows = [await _row(pr) for pr in prs[:20]]
    mine_to_act = sum(1 for pr in prs if P._can_act(pr, caps, actor, heads, own=True))
    out = {"intent": "procurement_status", "scope": "all requests" if scope is None else "the requests you can see in Procurement",
           "branch": match.get("branch") or "all stores", "only_mine": _me(spec), "open_total": len(prs), "by_stage": by_stage,
           "waiting_on_you": mine_to_act, "rows": rows, "oldest_first": True}
    if not prs:
        out["note"] = "No open procurement requests."
    return out


# ── 'what is the sale for today?' ────────────────────────────────────
def _sale_only(t: Dict[str, Any]) -> Dict[str, Any]:
    return {k: t.get(k) for k in ("turnover_net", "bills", "pieces", "gold_weight_g")}


async def today_sales_report(spec: Dict[str, Any], now: datetime, allowed, featured: str) -> Dict[str, Any]:
    from helpers.ai_sales_turnover import sales_turnover
    from routes.walk_in_summary import _latest_bill_date
    yday = now.replace(tzinfo=None) - timedelta(days=1)
    day = await _latest_bill_date(yday)
    note = None
    if day != yday.strftime("%Y-%m-%d"):
        note = f"Yesterday's sales ({yday.strftime('%d/%m/%Y')}) are not uploaded yet — showing the latest uploaded day."
    base = {"date_from": day, "date_to": day, "branch": spec.get("branch")}
    rep = await sales_turnover({**base, "group_by": "branch", "limit": 20}, now, allowed)
    if rep.get("error"):
        return {"intent": "today_sales_report", "error": rep["error"]}
    out: Dict[str, Any] = {"intent": "today_sales_report", "report_date": datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y"),
                           "branch": rep.get("branch"), "totals": _sale_only(rep.get("totals") or {}),
                           "stores": [{"store": r["key"], **_sale_only(r)} for r in rep.get("breakdown") or []],
                           "why_yesterday": "Sales are uploaded the next morning, so 'today' means the last full day.", **({"note": note} if note else {})}
    if featured:
        col = {"collection": featured}
        c_day = await sales_turnover({**base, "filters": col, "group_by": "branch", "limit": 20}, now, allowed)
        first = await db.sales_invoices.find_one({"collection": {"$regex": re.escape(featured), "$options": "i"}}, {"_id": 0, "date": 1}, sort=[("date", 1)])
        c_all = await sales_turnover({"date_from": first["date"], "date_to": day, "branch": spec.get("branch"), "filters": col}, now, allowed) if first else {}
        out["featured_collection"] = {"name": featured, "day": _sale_only(c_day.get("totals") or {}),
                                      "day_by_store": [{"store": r["key"], **_sale_only(r)} for r in c_day.get("breakdown") or []],
                                      "till_date": _sale_only(c_all.get("totals") or {}) if c_all and not c_all.get("error") else None,
                                      "till_date_from": datetime.strptime(first["date"], "%Y-%m-%d").strftime("%d/%m/%Y") if first else None}
    return out
