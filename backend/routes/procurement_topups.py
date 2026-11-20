"""pt.556 — budget top-up requests for over-budget requests (bills first of all). The requester's department head or the category head asks
for extra budget: a one-month top-up (Finance head approves) or a permanent rise of the monthly budget (Finance head, then the MD).
Approved one-month top-ups are added to that month's budget (procurement_budget.budgets_for); permanent ones raise the budget itself."""
import uuid
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from routes import procurement_alerts as alerts
from routes import procurement_budget as budget

router = APIRouter(prefix="/api/procurement", tags=["procurement-topups"])
COLL = "proc_budget_topups"
OPEN = ("pending_finance", "pending_md")
STATUS_LABEL = {"pending_finance": "Waiting for the Finance head", "pending_md": "Waiting for the MD", "approved": "Approved", "rejected": "Rejected"}
EDITABLE_PR = ("draft", "returned", "pending_line_manager", "pending_store_head", "pending_cluster_head", "pending_tech_validation", "pending_category_head", "pending_budget",
               "pending_operations", "pending_finance", "pending_md")   # before final approval — the budget check still matters


class TopupIn(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)
    scope: Literal["month", "permanent"] = "month"
    reason: str = Field(min_length=3, max_length=500)


class DecideIn(BaseModel):
    approve: bool
    note: Optional[str] = ""


def _ids(settings: dict, key: str) -> list:
    return [str(x) for x in (settings.get(key) or []) if str(x)]


async def _requesters(pr: dict, settings: dict) -> set:
    head = await alerts.requester_dept_head(pr, settings)
    return {x for x in [head, *[str(i) for i in (pr.get("category_owner_ids") or [])], *[str(i) for i in (pr.get("budget_approver_ids") or [])]] if x}


async def can_request(pr: dict, actor: dict, caps: dict, settings: dict) -> bool:
    if not (pr.get("budget") or {}).get("over") or pr.get("status") not in EDITABLE_PR:
        return False
    return bool(caps["admin"] or str(actor.get("employee_id") or "") in await _requesters(pr, settings))


def can_decide(t: dict, actor: dict, caps: dict, settings: dict) -> bool:
    eid = str(actor.get("employee_id") or "")
    if t["status"] == "pending_finance":
        return bool(eid in _ids(settings, "finance_ids") or caps["admin"])
    if t["status"] == "pending_md":
        return bool(eid in _ids(settings, "md_ids") or caps["admin"])
    return False


def _public(t: dict, actor: dict, caps: dict, settings: dict) -> dict:
    return {**{k: v for k, v in t.items() if k != "_id"}, "status_label": STATUS_LABEL.get(t["status"], t["status"]), "can_decide": can_decide(t, actor, caps, settings)}


async def for_pr(pr: dict, actor: dict, caps: dict, settings: dict) -> tuple:
    rows = [_public(t, actor, caps, settings) async for t in db[COLL].find({"pr_id": pr["pr_id"]}, {"_id": 0}).sort("created_at", -1)]
    return rows, (not any(r["status"] in OPEN for r in rows)) and await can_request(pr, actor, caps, settings)


async def _notify(t: dict, pr: dict, people_ids: list, head: str, lead: str, actor: Optional[dict], settings: dict, kind: str) -> list:
    from routes.procurement_po_approval import _is_test
    if await _is_test({"created_by": pr.get("requested_by")}):   # QA requests never reach real people
        return []
    people = await alerts._contacts({"employee_id": {"$in": people_ids}}) if people_ids else []
    link = alerts.pr_link(pr["pr_id"])
    rows = [("Request", f"{pr.get('number')} · {pr.get('category_name')} · {pr.get('branch')}"), ("Top-up", f"AED {t['amount']:,.2f} · {'this month only (' + t['month'] + ')' if t['scope'] == 'month' else 'every month from now on'}"),
            ("Asked by", (t.get("requested_by") or {}).get("name") or "—"), ("Why", t.get("reason") or "—"), ("Budget now", (pr.get("budget") or {}).get("headline") or "—")]
    wa = f"{head} | {lead} | AED {t['amount']:,.2f} · {t.get('reason') or ''} | Open: {link}"
    return await alerts._dispatch(kind=kind, pr=pr, people=people, wa_text=wa, subject=f"[Nishka One] {head}", html=alerts._html(head, lead, rows, "Open the request", link, "#B45309"),
                                  settings=settings, notif_title=head[:80], notif_type=f"proc_{kind}", exclude_id=str((actor or {}).get("employee_id") or "") or None)


@router.post("/requisitions/{pr_id}/budget-topup")
async def request_topup(pr_id: str, body: TopupIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_pr, _hist, _now, _who, next_number
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if pr.get("status") in EDITABLE_PR:
        pr["budget"] = await budget.snapshot(pr, settings)   # live while the request is open
    if not (pr.get("budget") or {}).get("over"):
        raise HTTPException(status_code=400, detail="This request is within budget — no top-up needed")
    if not await can_request(pr, actor, caps, settings):
        raise HTTPException(status_code=403, detail="Only the requester's department head or the category head can ask for a budget top-up")
    if await db[COLL].find_one({"pr_id": pr_id, "status": {"$in": list(OPEN)}}, {"_id": 1}):
        raise HTTPException(status_code=409, detail="A top-up for this request is already waiting for approval")
    snap = pr["budget"]
    worst = max((ln for ln in snap["lines"] if ln["over"]), key=lambda ln: ln["over_by"])
    t = {"topup_id": str(uuid.uuid4()), "number": await next_number("BTU"), "pr_id": pr_id, "pr_number": pr["number"], "category_id": snap["category_id"],
         "category_name": pr.get("category_name"), "branch": pr.get("branch"), "target": "company" if worst["scope"] == "company" else str(pr.get("branch") or "").upper(),
         "month": snap["month"], "scope": body.scope, "amount": round(float(body.amount), 2), "over_by": worst["over_by"], "reason": body.reason.strip(),
         "status": "pending_finance", "requested_by": _who(actor), "created_at": _now(), "history": [_hist(actor, "requested", body.reason.strip())]}
    await db[COLL].insert_one(dict(t))
    note = f"{t['number']}: AED {t['amount']:,.2f} {'for ' + t['month'] if t['scope'] == 'month' else 'added to the monthly budget'} — {t['reason']}"
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$push": {"history": _hist(actor, "budget_topup_requested", note)}})
    await _audit(actor, "budget_topup_requested", "requisition", pr_id, pr["number"], note, pr.get("branch", ""))
    alerts.kick(_notify(t, pr, _ids(settings, "finance_ids"), f"💰 Budget top-up to approve · {pr['number']}",
                        f"{actor.get('name')} asks for extra {pr.get('category_name')} budget so this request fits.", actor, settings, "budget_topup_request"))
    return _public(t, actor, caps, settings)


@router.post("/budget-topups/{topup_id}/decide")
async def decide_topup(topup_id: str, body: DecideIn, request: Request):
    from routes.procurement import SETTINGS_KEY, _audit, _ctx, _hist, _now, _who, get_settings
    actor, settings, caps = await _ctx(request)
    t = await db[COLL].find_one({"topup_id": topup_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Top-up request not found")
    if not can_decide(t, actor, caps, settings):
        raise HTTPException(status_code=403, detail=f"{STATUS_LABEL.get(t['status'], 'Closed')} — not yours to decide" if t["status"] in OPEN else "This top-up is already decided")
    note = (body.note or "").strip()
    if not body.approve and len(note) < 3:
        raise HTTPException(status_code=400, detail="Write why the top-up is rejected")
    pr = await db.proc_requisitions.find_one({"pr_id": t["pr_id"]}, {"_id": 0})
    stage = t["status"]
    if not body.approve:
        new = "rejected"
    elif stage == "pending_finance" and t["scope"] == "permanent" and _ids(settings, "md_ids"):
        new = "pending_md"
    else:
        new = "approved"
    upd = {"status": new, f"{stage}_by": _who(actor), f"{stage}_at": _now(), f"{stage}_note": note}
    await db[COLL].update_one({"topup_id": topup_id}, {"$set": upd, "$push": {"history": _hist(actor, "approved" if body.approve else "rejected", note)}})
    t.update(upd)
    msg = f"{t['number']} {'approved' if new == 'approved' else 'approved by Finance → MD' if new == 'pending_md' else 'rejected'}" + (f" — {note}" if note else "")
    if new == "approved" and t["scope"] == "permanent":   # the monthly budget itself goes up
        b = (settings.get("category_budgets") or {}).get(t["category_id"]) or {}
        b = b if isinstance(b, dict) else {"amount": b}
        if t["target"] == "company":
            b["amount"] = round(float(b.get("amount") or 0) + t["amount"], 2)
        else:
            b["branches"] = {**(b.get("branches") or {}), t["target"]: round(float((b.get("branches") or {}).get(t["target"]) or 0) + t["amount"], 2)}
        await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": {f"category_budgets.{t['category_id']}": b, "budgets_updated_at": _now(), "budgets_updated_by": actor.get("employee_id")}})
        await _audit(actor, "budgets_updated", "settings", SETTINGS_KEY, note=f"{t['category_name']}: +AED {t['amount']:,.2f} every month ({t['number']})")
    if pr:
        sets = {}
        if new == "approved" and pr.get("status") in EDITABLE_PR:
            sets["budget"] = await budget.snapshot(pr, await get_settings(), t["month"] if t["scope"] == "month" else None)
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {**({"$set": sets} if sets else {}), "$push": {"history": _hist(actor, f"budget_topup_{new}", msg)}})
        await _audit(actor, f"budget_topup_{new}", "requisition", pr["pr_id"], pr.get("number", ""), msg, pr.get("branch", ""))
        if new == "pending_md":
            alerts.kick(_notify(t, pr, _ids(settings, "md_ids"), f"💰 Budget rise to approve · {pr['number']}", f"Finance ({actor.get('name')}) approved a permanent budget rise — your approval is next.",
                                actor, settings, "budget_topup_md"))
        else:
            who = [str((t.get("requested_by") or {}).get("employee_id") or ""), str((pr.get("requested_by") or {}).get("employee_id") or "")]
            alerts.kick(_notify(t, {**pr, **sets}, [x for x in dict.fromkeys(who) if x], f"{'✅' if new == 'approved' else '✋'} Budget top-up {new} · {pr['number']}",
                                f"{actor.get('name')} {new} the top-up" + (f": {note}" if note else "."), actor, settings, f"budget_topup_{new}"))
    return _public(t, actor, caps, settings)


@router.get("/budget-topups")
async def list_topups(request: Request, status: str = "open"):
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    q = {"status": {"$in": list(OPEN)}} if status == "open" else {}
    eid = str(actor.get("employee_id") or "")
    if not (caps["admin"] or caps["finance"] or eid in _ids(settings, "md_ids")):
        q["requested_by.employee_id"] = eid
    rows = [_public(t, actor, caps, settings) async for t in db[COLL].find(q, {"_id": 0}).sort("created_at", -1).limit(200)]
    return {"rows": rows, "count": len(rows)}
