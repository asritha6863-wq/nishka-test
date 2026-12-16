r"""Internal Controller module, section 1 (the part the app did not have): the IC's purchase review queue with the department's yearly budget.
The purchase chain itself (stages, who may act, quotations, PO, GRN, invoices, payments) is the existing procurement module and is not changed.
The IC acts with the existing endpoints  POST /api/procurement/requisitions/{id}/approve | return | reject  (they already check who may act at each stage).
This file only adds what the IC needs to decide: the queue ("Purchase Approvals") and the budget panel of the requester's department.
Read only. Who: the IC, the Admin, and the other people who may read budgets."""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Request
from database import db
from helpers.hr_access import load_actor, norm_dept, today_uae
from routes.ic_budget import _full_viewer, aed, budget_check, dept_position, is_ic
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ic/purchase", tags=["Internal Controller · Purchases"])
IC_STAGE = "pending_budget"             # the existing "Budget" stage of the purchase chain is the IC review
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
async def _user(request: Request) -> dict:
    u = await load_actor(request)
    if not (is_ic(u) or _full_viewer(u)):
        _bad("Only the Internal Controller can see this.", 403)
    return u
def _fils(v) -> int:
    from decimal import ROUND_HALF_UP, Decimal
    return int((Decimal(str(v or 0)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
def _brief(pr: dict) -> dict:
    by = pr.get("requested_by") or {}
    return {"pr_id": pr["pr_id"], "number": pr.get("number"), "status": pr.get("status"), "department": norm_dept(pr.get("for_department")), "est_total": aed(_fils(pr.get("est_total"))),
            "requested_by": by.get("name") if isinstance(by, dict) else str(by or ""), "requested_by_id": by.get("employee_id") if isinstance(by, dict) else None,
            "created_at": pr.get("created_at"), "stage_entered_at": pr.get("stage_entered_at"), "request_type": pr.get("request_type"), "lines": len(pr.get("lines") or [])}
FIELDS = {"_id": 0, "pr_id": 1, "number": 1, "status": 1, "for_department": 1, "est_total": 1, "requested_by": 1, "created_at": 1, "stage_entered_at": 1, "request_type": 1, "lines": 1, "approvals": 1}
@router.get("/dept-check")
async def dept_check(request: Request, amount: float = 0, department: Optional[str] = None, pr_id: Optional[str] = None):
    """For the New request form: the department budget this request is charged to, before and after it. Any signed-in requester.
    Department = the one picked on the form ("for department"), else the requester's own department."""
    u = await load_actor(request)
    d = norm_dept(department or u.get("department") or "")
    return await budget_check({"for_department": d, "est_total": max(float(amount or 0), 0), "pr_id": pr_id})


@router.get("/queue")
async def queue(request: Request, tab: str = "waiting", q: Optional[str] = None, department: Optional[str] = None):
    u = await _user(request)
    me = u["employee_id"]
    waiting = await db.proc_requisitions.find({"status": IC_STAGE}, FIELDS).sort("stage_entered_at", 1).to_list(1000)
    done = await db.proc_requisitions.find({"approvals.by.employee_id": me}, FIELDS).sort("created_at", -1).to_list(300)
    rows = {"waiting": waiting, "done": done}.get(tab)
    if rows is None:
        _bad("Choose waiting or done.")
    if department:
        rows = [r for r in rows if norm_dept(r.get("for_department")) == norm_dept(department)]
    if q:
        s = q.strip().lower()
        rows = [r for r in rows if s in f"{r.get('number')} {norm_dept(r.get('for_department'))} {(r.get('requested_by') or {}).get('name', '')}".lower()
                or any(s in str(ln.get("description", "")).lower() for ln in r.get("lines") or [])]
    return {"counts": {"waiting": len(waiting), "done": len(done)}, "items": [_brief(r) for r in rows[:200]]}
@router.get("/{pr_id}/panel")
async def panel(pr_id: str, request: Request):
    u = await _user(request)
    pr = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    if not pr:
        _bad("Purchase request not found.", 404)
    est = _fils(pr.get("est_total"))
    pos = await dept_position(pr.get("for_department") or "", exclude_pr_id=pr_id)
    used_after = pos["spent"] + pos["committed"] + est
    budget = pos["budget"]
    if pos["state"] == "no_year":
        note, flag = "No financial year is set for today.", "no_year"
    elif pos["state"] == "not_approved":
        note, flag = "Budget not approved", "not_approved"
    elif not budget:
        note, flag = "This department has no budget this year.", "no_budget"
    elif used_after > budget:
        note, flag = f"Over budget by {aed(used_after - budget)} after this request.", "over"
    elif used_after * 100 >= budget * 80:
        note, flag = f"{round(used_after * 100 / budget, 1)}% of the budget would be used after this request.", "warn"
    else:
        note, flag = "Within budget.", "ok"
    by = pr.get("requested_by") or {}
    rid = by.get("employee_id") if isinstance(by, dict) else None
    hist = await db.proc_requisitions.find({"requested_by.employee_id": rid}, {"_id": 0, "status": 1, "est_total": 1, "created_at": 1}).to_list(2000) if rid else []
    year_ago = today_uae().replace(year=today_uae().year - 1).isoformat()
    recent = [h for h in hist if str(h.get("created_at") or "") >= year_ago]
    out = {"request": {**_brief(pr), "lines": [{"description": ln.get("description"), "qty": ln.get("qty"), "unit": ln.get("unit"), "unit_price": ln.get("unit_price"), "total": ln.get("total")} for ln in pr.get("lines") or []],
                       "justification": pr.get("justification"), "history": [{"at": h.get("at"), "action": h.get("action"), "by": (h.get("by") or {}).get("name"), "note": h.get("note")} for h in pr.get("history") or []]},
           "budget": {"year": pos["fy"], "state": pos["state"], "approved": aed(budget), "spent": aed(pos["spent"]), "committed": aed(pos["committed"]), "this_request": aed(est),
                      "in_approval": aed(pos.get("in_approval", 0)), "remaining": aed(max(budget - pos["spent"] - pos["committed"], 0)), "remaining_after": aed(max(budget - used_after, 0)), "over_by": aed(max(used_after - budget, 0)) if budget else "0.00",
                      "pct_used_after": round(used_after * 100 / budget, 1) if budget else None, "flag": flag, "note": note},
           "requester": {"name": by.get("name") if isinstance(by, dict) else str(by), "requests_12m": len(recent), "total_12m": aed(sum(_fils(h.get("est_total")) for h in recent)),
                         "rejected_12m": sum(1 for h in recent if h.get("status") == "rejected"), "returned_or_draft_12m": sum(1 for h in recent if h.get("status") == "draft")},
           "can_act_here": pr.get("status") == IC_STAGE, "act_with": "/api/procurement/requisitions/{pr_id}/approve | return | reject"}
    return out
