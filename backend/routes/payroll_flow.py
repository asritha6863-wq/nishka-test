"""pt.527 — payroll approval steps (owner's rule: HR prepares → Finance approves → HR finalises), set in Payroll Settings by 007 only.
Salary amounts (runs, payslips, analytics) are locked to HR / Super Admin / 007 (pt.543 — approvers no longer open them; only a
personal Permission Center grant adds someone). Staff on annual leave that month have their payslip held until HR releases it."""
import logging
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.permissions import is_full_access, verify_permission
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/payroll", tags=["Payroll approvals"])
FLOW_ID = "PAYROLL_FLOW"
# mode: "all" = every approver of the step must approve · "any" = one of them is enough (007 can change both)
DEFAULT_STEPS = [{"label": "Finance approval", "approvers": ["107", "036"], "mode": "all"}, {"label": "HR final processing", "approvers": ["110"], "mode": "any"}]
FINAL = ("finalised", "coo_approved")  # coo_approved = runs finished before pt.527


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _eid(actor: dict) -> str:
    return str((actor or {}).get("employee_id") or "")


def is_owner(actor: dict) -> bool:
    return _eid(actor) == "007" or (actor.get("role") or "").strip().lower() == "superadmin"


async def can_open(eid, action: str = "view") -> bool:
    """pt.543 — Payroll Processing / Payslips (salary amounts) are locked to Super Admin, 007 and HR; anyone else only with a
    personal 'Employee Salaries' grant in the Permission Center. Role-wide grants and the approval steps no longer open them."""
    eid = str(eid or "")
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1}) if eid else None
    if not u:
        return False
    role = (u.get("role") or "").strip().lower()
    if is_full_access(eid, role):
        return True
    ov = await db.user_rbac_overrides.find_one({"employee_id": eid}, {"_id": 0})
    if ov and "permissions" in ov:
        from helpers.module_registry import override_permissions
        mine = (await override_permissions(ov)).get("payroll_salary")
        if mine is not None:
            return action in mine
    return role == "hr" and await verify_permission(eid, "payroll_salary", action)


async def steps() -> List[dict]:
    """Saved approval steps, keeping only people who can open payroll; a step left with nobody goes to 007 (who sets the steps)."""
    doc = await db.payroll_settings.find_one({"settings_id": FLOW_ID}, {"_id": 0}) or {}
    out = []
    for s in doc.get("steps") or DEFAULT_STEPS:
        ids = [str(a) for a in s.get("approvers") or []]
        keep = [a for a in ids if await can_open(a)]
        out.append({**s, "approvers": keep or ["007"], "locked_out": [a for a in ids if a not in keep]})
    return out


async def approver_ids() -> set:
    return {str(e) for s in await steps() for e in s.get("approvers") or []}


async def rights(request: Request) -> dict:
    """{actor, view, update, approver} — who may see salary amounts / prepare payroll / approve a step."""
    actor = current_actor(request) or {}
    eid = _eid(actor)
    return {"actor": actor, "view": await can_open(eid, "view"), "update": await can_open(eid, "update"), "approver": eid in await approver_ids()}


async def need_view(request: Request, run: Optional[dict] = None) -> dict:
    r = await rights(request)
    if r["view"]:
        return r
    raise HTTPException(status_code=403, detail="Payroll Processing and Payslips are locked to HR, Super Admin and 007")


async def need_update(request: Request) -> dict:
    r = await rights(request)
    if not r["update"]:
        raise HTTPException(status_code=403, detail="Only HR, Super Admin and 007 (or people given 'Employee Salaries' → Upload in the Permission Center) can do this")
    return r


async def _named(ids: List[str]) -> List[dict]:
    rows = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1})}
    return [{"employee_id": i, "name": (rows.get(i) or {}).get("name") or i} for i in ids]


async def _whatsapp(ids: List[str], text: str, kind: str) -> None:
    from routes.approval_engine import _person
    from routes.whatsapp_service import send_whatsapp_text
    for eid in dict.fromkeys(str(i) for i in ids if i):
        p = await _person(eid)
        if not p or p.get("test") or not p.get("mobile"):
            continue
        try:
            await send_whatsapp_text(p["mobile"], text, context={"module": "routes.payroll_flow", "kind": kind, "employee_id": eid})
        except Exception as e:  # noqa: BLE001 — a failed nudge never blocks the approval
            logger.warning("[payroll-flow] WhatsApp to %s failed: %s", eid, e)


def _title(run: dict) -> str:
    import calendar
    return f"{calendar.month_name[run['month']]} {run['year']} payroll"


async def _notify_step(run: dict, i: int, flow: List[dict]) -> None:
    from routes.procurement_alerts import app_url
    text = (f"🧾 {_title(run)} is waiting for your approval ({flow[i]['label']}): {run.get('employee_count')} staff · net "
            f"{run.get('currency', 'AED')} {run.get('total_net', 0):,.0f}. Please open the portal → Payroll Processing: {app_url()}")
    await _whatsapp(flow[i].get("approvers") or [], text, "payroll_step")


@router.get("/flow")
async def get_flow(request: Request):
    actor = current_actor(request) or {}
    if not (is_owner(actor) or await can_open(_eid(actor))):
        raise HTTPException(status_code=403, detail="Payroll is locked to HR, Super Admin and 007")
    flow = await steps()
    return {"steps": [{"label": s["label"], "mode": s.get("mode") or "any", "approvers": await _named([str(x) for x in s.get("approvers") or []])} for s in flow],
            "locked_out": await _named(list(dict.fromkeys(a for s in flow for a in s.get("locked_out") or []))), "can_edit": is_owner(actor)}


class StepIn(BaseModel):
    label: str
    approvers: List[str]
    mode: str = "any"


class FlowIn(BaseModel):
    steps: List[StepIn]


@router.put("/flow")
async def put_flow(body: FlowIn, request: Request):
    actor = current_actor(request) or {}
    if not is_owner(actor):
        raise HTTPException(status_code=403, detail="Only 007 can change the payroll approval steps")
    clean = []
    for s in body.steps:
        ids = [str(x).strip() for x in s.approvers if str(x).strip()]
        if not s.label.strip() or not ids:
            raise HTTPException(status_code=400, detail="Every step needs a name and at least one approver")
        found = set(await db.users.distinct("employee_id", {"employee_id": {"$in": ids}, "is_active": {"$ne": False}}))
        missing = [i for i in ids if i not in found]
        if missing:
            raise HTTPException(status_code=400, detail=f"Not an active employee: {', '.join(missing)}")
        shut = [x["name"] + f" ({x['employee_id']})" for x in await _named([i for i in ids if not await can_open(i)])]
        if shut:
            raise HTTPException(status_code=400, detail=f"{', '.join(shut)} can't open payroll — it is locked to HR, Super Admin and 007 "
                                                         "(007 can give one person access in the Permission Center → Employee Salaries first)")
        if s.mode not in ("any", "all"):
            raise HTTPException(status_code=400, detail="Each step is approved by 'any' one approver or 'all' of them")
        clean.append({"label": s.label.strip()[:60], "approvers": list(dict.fromkeys(ids)), "mode": s.mode})
    if not clean:
        raise HTTPException(status_code=400, detail="Keep at least one approval step")
    await db.payroll_settings.update_one({"settings_id": FLOW_ID}, {"$set": {"settings_id": FLOW_ID, "steps": clean, "updated_by": _eid(actor), "updated_at": _now()}}, upsert=True)
    await db.audit_log.insert_one({"action": "payroll_flow_set", "by": _eid(actor), "steps": clean, "at": _now()})
    return await get_flow(request)


async def _run(run_id: str) -> dict:
    run = await db.payroll_runs.find_one({"run_id": run_id}, {"_id": 0})
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    return run


class NoteIn(BaseModel):
    remarks: str = ""


@router.post("/runs/{run_id}/submit")
async def submit_run(run_id: str, body: NoteIn, request: Request):
    """HR sends the prepared payroll to the first approval step."""
    r = await need_update(request)
    run = await _run(run_id)
    if run["status"] not in ("draft", "rejected"):
        raise HTTPException(status_code=400, detail="Only a draft or sent-back payroll can be sent for approval")
    flow = await steps()
    by = _eid(r["actor"])
    await db.payroll_runs.update_one({"run_id": run_id}, {"$set": {"status": "pending", "step": 0, "step_label": flow[0]["label"], "step_done": [], "steps": flow, "submitted_by": by,
                                                                    "submitted_at": _now(), "updated_at": _now()},
                                                           "$push": {"history": {"action": "submitted", "by": by, "at": _now(), "remarks": body.remarks.strip()[:300]}}})
    run = await _run(run_id)
    await _notify_step(run, 0, flow)
    return run


class DecideIn(BaseModel):
    approve: bool
    remarks: str = ""


async def _apply_advances(run_id: str) -> None:
    """When payroll is final: the advance instalments on the payslips are booked against each advance."""
    now = _now()
    async for ps in db.payslips.find({"run_id": run_id}, {"_id": 0, "employee_id": 1, "deductions": 1}):
        if not any("Advance" in d.get("name", "") for d in ps.get("deductions", [])):
            continue
        async for adv in db.advances.find({"employee_id": ps["employee_id"], "status": "active"}, {"_id": 0}):
            inst = adv.get("monthly_installment", 0)
            total = adv.get("total_paid", 0) + inst
            left = adv.get("amount", 0) - total
            await db.advances.update_one({"advance_id": adv["advance_id"]}, {
                "$push": {"payments": {"amount": inst, "paid_by": "payroll", "note": f"Payroll {run_id}", "date": now}},
                "$set": {"total_paid": total, "remaining_balance": max(0, left), "status": "paid" if left <= 0 else "active", "updated_at": now}})


@router.post("/runs/{run_id}/decide")
async def decide_run(run_id: str, body: DecideIn, request: Request):
    """The approver of the current step approves (→ next step, or final) or sends it back to HR with a reason."""
    actor = current_actor(request) or {}
    run = await _run(run_id)
    if run["status"] != "pending":
        raise HTTPException(status_code=400, detail="This payroll is not waiting for approval")
    flow = run.get("steps") or await steps()
    i, by = int(run.get("step") or 0), _eid(actor)
    if not await can_open(by):
        raise HTTPException(status_code=403, detail="Payroll is locked to HR, Super Admin and 007")
    if by not in {str(x) for x in flow[i].get("approvers") or []} and not is_owner(actor):
        raise HTTPException(status_code=403, detail=f"Waiting for {flow[i]['label']} — you are not an approver of this step")
    if not body.approve and not body.remarks.strip():
        raise HTTPException(status_code=400, detail="Please give a reason for sending it back")
    hist = {"action": "approved" if body.approve else "sent_back", "step": flow[i]["label"], "by": by, "by_name": actor.get("name") or by, "at": _now(), "remarks": body.remarks.strip()[:300]}
    done = [str(x) for x in run.get("step_done") or []]
    waiting = [str(a) for a in flow[i].get("approvers") or [] if str(a) not in done + [by]]
    if body.approve and by in done:
        raise HTTPException(status_code=400, detail="You have already approved this step — waiting for the other approver(s)")
    if not body.approve:
        upd = {"status": "rejected", "step": None, "step_label": None, "step_done": []}
    elif flow[i].get("mode") == "all" and waiting and not is_owner(actor):
        upd = {"step_done": done + [by]}  # both Finance approvers must approve — stay on this step
    elif i + 1 < len(flow):
        upd = {"step": i + 1, "step_label": flow[i + 1]["label"], "step_done": []}
    else:
        upd = {"status": "finalised", "step": None, "step_label": None, "step_done": [], "finalised_by": by, "finalised_at": _now()}
    await db.payroll_runs.update_one({"run_id": run_id}, {"$set": {**upd, "updated_at": _now()}, "$push": {"history": hist}})
    run = await _run(run_id)
    if upd.get("status") == "finalised":
        await _apply_advances(run_id)
        await _release_paid_together(run_id, by)
        await _whatsapp([run.get("submitted_by") or run.get("generated_by")], f"✅ {_title(run)} is final — payslips are now visible to staff.", "payroll_final")
    elif upd.get("status") == "rejected":
        await _whatsapp([run.get("submitted_by") or run.get("generated_by")], f"↩️ {_title(run)} was sent back by {hist['by_name']} ({hist['step']}): {hist['remarks']}", "payroll_sent_back")
    elif "step" in upd:
        await _notify_step(run, i + 1, flow)
    return run


class HoldIn(BaseModel):
    on: bool
    reason: str = ""


@router.post("/payslips/{payslip_id}/hold")
async def hold_payslip(payslip_id: str, body: HoldIn, request: Request):
    """Hold a salary (annual leave — paid when back in town) or release it."""
    r = await need_update(request)
    ps = await db.payslips.find_one({"payslip_id": payslip_id}, {"_id": 0, "run_id": 1, "hold": 1})
    if not ps:
        raise HTTPException(status_code=404, detail="Payslip not found")
    by = _eid(r["actor"])
    hold = {**(ps.get("hold") or {}), "on": body.on, ("held_by" if body.on else "released_by"): by, ("held_at" if body.on else "released_at"): _now()}
    if body.on:
        hold["reason"] = body.reason.strip()[:200] or hold.get("reason") or "Held by HR"
    await db.payslips.update_one({"payslip_id": payslip_id}, {"$set": {"hold": hold}})
    await _recount(ps["run_id"])
    await db.audit_log.insert_one({"action": "payslip_hold" if body.on else "payslip_release", "payslip_id": payslip_id, "by": by, "at": _now()})
    return await db.payslips.find_one({"payslip_id": payslip_id}, {"_id": 0})


async def _recount(run_id: str) -> None:
    held = [p async for p in db.payslips.find({"run_id": run_id, "hold.on": True}, {"_id": 0, "net_pay": 1})]
    await db.payroll_runs.update_one({"run_id": run_id}, {"$set": {"held_count": len(held), "held_net": round(sum(p.get("net_pay", 0) for p in held), 2)}})


async def held_before(year: int, month: int) -> dict:
    """{employee_id: [held payslips of earlier final months]} — paid together with this month's salary once the person is back."""
    runs = await db.payroll_runs.distinct("run_id", {"status": {"$in": list(FINAL)}, "$or": [{"year": {"$lt": year}}, {"year": year, "month": {"$lt": month}}]})
    out: dict = {}
    async for p in db.payslips.find({"run_id": {"$in": runs}, "hold.on": True}, {"_id": 0, "payslip_id": 1, "employee_id": 1, "month": 1, "year": 1, "net_pay": 1}):
        out.setdefault(p["employee_id"], []).append({k: p[k] for k in ("payslip_id", "month", "year", "net_pay")})
    return out


async def _release_paid_together(run_id: str, by: str) -> None:
    """Payroll final: the held salaries carried on its payslips are released (paid with this month's salary)."""
    runs = set()
    async for ps in db.payslips.find({"run_id": run_id, "held_release.0": {"$exists": True}}, {"_id": 0, "held_release": 1}):
        for h in ps["held_release"]:
            old = await db.payslips.find_one_and_update({"payslip_id": h["payslip_id"], "hold.on": True},
                                                        {"$set": {"hold.on": False, "hold.released_by": by, "hold.released_at": _now(), "hold.released_in": run_id}})
            if old:
                runs.add(old["run_id"])
    for r in runs:
        await _recount(r)
