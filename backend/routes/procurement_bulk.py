"""pt.569 — Approve all on every procurement approval list (owner: "anyone who has an approval thing gets the same"):
requests waiting for my step, POs waiting for my signature box, supplier payments waiting for my approval — one confirm for all,
or only the ticked ones. Same rules as tapping Approve on each: what needs a note (over budget, technical validation) is left
for the approver to open, and nothing outside the caller's own approval inbox is touched."""
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

router = APIRouter(prefix="/api/procurement", tags=["procurement"])

LISTS = {"requisitions": ("requisitions", "pr_id"), "pos": ("pos_to_approve", "po_id"), "payments": ("payments_to_approve", "req_id")}
NOUN = {"requisitions": ("request", "requests"), "pos": ("purchase order", "purchase orders"), "payments": ("supplier payment", "supplier payments")}


class BulkIn(BaseModel):
    kind: Literal["requisitions", "pos", "payments"]
    ids: Optional[List[str]] = None   # only the ticked ones; empty / missing = everything in my list


async def _one_pr(row: dict, actor: dict, settings: dict, caps: dict, heads: dict) -> Optional[str]:
    """None = approved; otherwise why it needs to be opened."""
    from routes import procurement as P
    pr = await db.proc_requisitions.find_one({"pr_id": row["pr_id"]}, {"_id": 0})
    stage = (pr or {}).get("status")
    if not pr or stage not in P.PR_STAGES or stage == "pending_issue":
        return "not waiting for an approval any more" if stage != "pending_issue" else "to be issued from HO — open it"
    if not P._can_act(pr, caps, actor, heads):
        return "not your step any more"
    if stage == "pending_tech_validation":
        return "technical validation needs your recommendation — open it"
    if stage == "pending_finance":
        snap = await P.budget.snapshot(pr, settings)
        if snap and snap.get("over"):
            return "over budget — open it to add the override note"
    on_behalf = bool(caps["admin"] and not P._can_act(pr, caps, actor, heads, own=True))
    await P._finish_stage(pr["pr_id"], pr, stage, actor, settings, "", caps=caps, on_behalf=on_behalf)
    return None


async def _one_po(row: dict, eid: str) -> Optional[str]:
    from routes import procurement_po_approval as POA
    po = await db.proc_purchase_orders.find_one({"po_id": row["po_id"]}, {"_id": 0})
    if not po:
        return "not found"
    await POA.decide(po, eid, "approve", "", "app")
    return None


async def _one_pay(row: dict, eid: str, caps: dict) -> Optional[str]:
    from routes import procurement_payreq as PAY
    rec = await db[PAY.COLL].find_one({"req_id": row["req_id"]}, {"_id": 0})
    if not rec or rec.get("status") != "requested":
        return "not waiting for approval any more"
    await PAY.decide(rec, eid, "approve", "", "app", admin=bool(caps["admin"]))
    return None


@router.post("/approvals/approve-all")
async def approve_all(body: BulkIn, request: Request):
    from routes import procurement as P
    actor, settings, caps = await P._ctx(request)
    eid = str(actor.get("employee_id") or "")
    key, idf = LISTS[body.kind]
    rows = (await P.approvals_inbox(request)).get(key) or []
    want = {str(x) for x in body.ids or []}
    rows = [r for r in rows if not want or str(r.get(idf)) in want]
    if not rows:
        raise HTTPException(status_code=400, detail="Nothing waiting for your approval in this list")
    heads = await P.alerts.branch_heads() if body.kind == "requisitions" else {}
    approved, skipped = [], []
    for r in rows:
        try:
            why = await (_one_pr(r, actor, settings, caps, heads) if body.kind == "requisitions" else _one_po(r, eid) if body.kind == "pos" else _one_pay(r, eid, caps))
        except HTTPException as e:
            why = str(e.detail)
        (approved.append(r["number"]) if why is None else skipped.append({"number": r["number"], "reason": why}))
    one, many = NOUN[body.kind]
    msg = f"Approved {len(approved)} {one if len(approved) == 1 else many}" + (f" · {len(skipped)} left for you to open: " + "; ".join(f"{s['number']} — {s['reason']}" for s in skipped) if skipped else "")
    await P._audit(actor, "bulk_approved", "approvals", body.kind, "", f"{msg} ({', '.join(approved)})"[:900])
    return {"approved": approved, "skipped": skipped, "message": msg}
