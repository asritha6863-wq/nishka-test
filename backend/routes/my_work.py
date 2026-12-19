"""Home "My work": what waits for THIS person today, from every module, with a link to act. Each part is counted only if it applies to them.
GET /api/my-work"""
import asyncio
import logging
from fastapi import APIRouter, Request
from database import db
from helpers.hr_access import has_cap, is_admin, is_chairman, load_actor, role_of, today_uae

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["My work"])


async def _safe(coro):
    try:
        return await coro
    except Exception as e:  # noqa: BLE001  (no permission for a module = nothing to do there)
        logger.debug("[my-work] part skipped: %s", e)
        return []


async def _approvals(request):
    from routes import procurement as P
    from routes import procurement_alerts as alerts
    actor, settings, caps = await P._ctx(request)
    rows = await P._inbox_rows(actor, caps, await alerts.branch_heads(), settings)
    return [{"key": "approvals", "label": "Purchase requests to approve", "count": len(rows), "path": "/procurement", "icon": "cart-outline", "tone": "bad"}] if rows else []


async def _tasks(u):
    me, t = u["employee_id"], today_uae().isoformat()
    q = {"$or": [{"assigned_to": me}, {"assignees": me}], "status": {"$in": ["todo", "in_progress"]}}
    late = await db.tasks.count_documents({**q, "due_date": {"$lt": t, "$nin": [None, ""]}})
    today = await db.tasks.count_documents({**q, "due_date": t})
    review = await db.tasks.count_documents({"assigned_by": me, "status": "in_review"})
    out = []
    if late:
        out.append({"key": "tasks_late", "label": "Overdue tasks", "count": late, "path": "/task?tab=overdue", "icon": "alert-circle-outline", "tone": "bad"})
    if today:
        out.append({"key": "tasks_today", "label": "Tasks due today", "count": today, "path": "/task?tab=today", "icon": "checkbox-outline", "tone": "warn"})
    if review:
        out.append({"key": "tasks_review", "label": "Tasks to check (in review)", "count": review, "path": "/task?tab=in_review", "icon": "eye-outline", "tone": "warn"})
    return out


async def _interviews(u):
    from routes.hr_hiring import may_conduct
    n = 0
    async for r in db.hr_interviews.find({"status": "active"}, {"_id": 0, "level": 1, "job_id": 1, "assigned_to": 1}):
        j = await db.hr_jobs.find_one({"job_id": r["job_id"]}, {"_id": 0, "department": 1, "title": 1, "job_code": 1})
        if j and await may_conduct(u, r["level"], j, r):
            n += 1
    return [{"key": "interviews", "label": "Interviews waiting for you", "count": n, "path": "/hr/interviews", "icon": "chatbubbles-outline", "tone": "warn"}] if n else []


async def _control(u):
    out = []
    if has_cap(u, "internal_controller") or is_admin(u):
        n = await db.hr_vacancies.count_documents({"status": "ic_review", "requested_by": {"$ne": u["employee_id"]}})
        if n:
            out.append({"key": "vacancies", "label": "Vacancy requests to check", "count": n, "path": "/hr/vacancies", "icon": "document-text-outline", "tone": "warn"})
        n = await db.proc_requisitions.count_documents({"status": "pending_budget"})
        if n:
            out.append({"key": "ic_purchases", "label": "Purchases at the budget check", "count": n, "path": "/ic/purchases", "icon": "wallet-outline", "tone": "warn"})
    if is_chairman(u):
        n = await db.proc_requisitions.count_documents({"status": "pending_chairman"})
        if n:
            out.append({"key": "over_budget", "label": "Purchases over budget to approve", "count": n, "path": "/procurement", "icon": "alert-circle-outline", "tone": "bad"})
        n = len([y async for y in db.ic_fin_years.find({}, {"_id": 0, "versions": 1}) if y["versions"] and y["versions"][-1].get("status") == "submitted"])
        if n:
            out.append({"key": "budget_approve", "label": "Budget to approve", "count": n, "path": "/ic/budget", "icon": "cash-outline", "tone": "bad"})
        n = await db.hr_vacancies.count_documents({"status": "chairman_review"})
        if n:
            out.append({"key": "vac_chair", "label": "Vacancy requests to approve", "count": n, "path": "/hr/vacancies", "icon": "document-text-outline", "tone": "warn"})
    if role_of(u) in ("hr",) or is_admin(u):
        n = await db.hr_complaints.count_documents({"status": "open"})
        if n:
            out.append({"key": "complaints", "label": "New complaints", "count": n, "path": "/hr/complaints", "icon": "chatbox-ellipses-outline", "tone": "warn"})
    return out


async def _budget(u):
    from helpers.hr_access import departments_headed
    from routes.ic_budget import build_report, current_fy
    heads = await departments_headed(u)
    fy = await current_fy() if heads else None
    if not fy:
        return []
    rows = [r for r in (await build_report(fy, set(heads)))["rows"] if r["flag"] in ("over", "warn")]
    return [{"key": f"budget_{r['department']}", "label": f"{r['department']} budget {'over' if r['flag'] == 'over' else str(r['pct_used']) + '% used'}", "count": None,
             "path": "/ic/budget", "icon": "wallet-outline", "tone": "bad" if r["flag"] == "over" else "warn"} for r in rows]


@router.get("/my-work")
async def my_work(request: Request):
    u = await load_actor(request)
    parts = await asyncio.gather(_safe(_approvals(request)), _safe(_tasks(u)), _safe(_interviews(u)), _safe(_control(u)), _safe(_budget(u)))
    items = [i for p in parts for i in p]
    items.sort(key=lambda i: {"bad": 0, "warn": 1}.get(i["tone"], 2))
    return {"items": items, "total": sum(i["count"] or 1 for i in items)}
