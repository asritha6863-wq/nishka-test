"""HR dashboard numbers: one call that returns only what the signed-in person may see.

  requests   vacancy requests the person may see, counted by status (same visibility rule as the list)
  waiting    things waiting for THIS person (Internal Controller queue, Chairman queue, their own returned requests)
  hr         jobs, candidates, applications per day, talent pool: for the HR Manager, recruiters and the Admin only
"""
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Request

from database import db
from helpers.hr_access import UAE, departments_headed, has_cap, is_admin, is_chairman, is_hr_manager, load_actor, role_of, today_uae
from routes.hr_vacancy import _visible_filter

router = APIRouter(prefix="/api/hr", tags=["HR · Dashboard"])
DAYS = 14
IN_PROCESS = ("shortlisted", "invited", "interviewing", "offered", "joined")


def _pct(a: int, b: int) -> Optional[int]:
    return round(100 * a / b) if b else None


@router.get("/dashboard")
async def dashboard(request: Request):
    u = await load_actor(request)
    me = u["employee_id"]
    vis = await _visible_filter(u)
    counts = {r["_id"]: r["n"] for r in await db.hr_vacancies.aggregate([{"$match": vis or {}}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(20)}
    decided = counts.get("approved", 0) + counts.get("rejected", 0)
    requests = {"by_status": counts, "total": sum(counts.values()), "approval_rate": _pct(counts.get("approved", 0), decided)}

    waiting = {}
    if has_cap(u, "internal_controller") or is_admin(u):
        waiting["to_verify"] = await db.hr_vacancies.count_documents({"status": "ic_review", "requested_by": {"$ne": me}})
    if is_chairman(u):
        waiting["to_approve"] = await db.hr_vacancies.count_documents({"status": "chairman_review", "chairman_interview": True, "requested_by": {"$ne": me}})
    waiting["returned_to_me"] = await db.hr_vacancies.count_documents({"status": "returned", "requested_by": me})
    waiting["my_drafts"] = await db.hr_vacancies.count_documents({"status": "draft", "requested_by": me})
    from helpers.hr_hiring import waiting_interviews_for
    waiting["interviews_to_do"] = await waiting_interviews_for(u)
    waiting["post_approvals"] = await db.hr_post_assignments.count_documents({"status": "pending", "approver_ids": me})

    out = {"person": {"employee_id": me, "name": u.get("name"), "role": role_of(u)}, "requests": requests, "waiting": waiting, "hr": None,
           "departments_headed": await departments_headed(u)}

    if is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter"):
        jobs = await db.hr_jobs.find({"status": "open"}, {"_id": 0, "openings": 1, "headcount": 1}).to_list(1000)
        stages = {r["_id"]: r["n"] for r in await db.hr_candidates.aggregate([{"$match": {"job_id": {"$ne": None}}}, {"$group": {"_id": "$stage", "n": {"$sum": 1}}}]).to_list(20)}
        with_job = sum(stages.values())
        start = today_uae() - timedelta(days=DAYS - 1)
        per_day = {(start + timedelta(days=i)).isoformat(): 0 for i in range(DAYS)}
        since = start.isoformat()
        async for c in db.hr_candidates.find({"created_at": {"$gte": since}}, {"_id": 0, "created_at": 1}):
            try:
                from datetime import datetime, timezone
                d = datetime.fromisoformat(c["created_at"].replace("Z", "+00:00")).astimezone(UAE).date().isoformat()
            except Exception:  # noqa: BLE001
                continue
            if d in per_day:
                per_day[d] += 1
        avg = await db.hr_candidates.aggregate([{"$match": {"score.total": {"$ne": None}}}, {"$group": {"_id": None, "avg": {"$avg": "$score.total"}, "n": {"$sum": 1}}}]).to_list(1)
        week = list(per_day.values())[-7:]
        out["hr"] = {
            "open_jobs": len(jobs), "openings": sum((j.get("openings") or j.get("headcount") or 0) for j in jobs),
            "candidates": {"total": with_job, "by_stage": stages, "new_7_days": sum(week), "bank_only": await db.hr_candidates.count_documents({"job_id": None})},
            "applications_per_day": [{"date": d, "count": n} for d, n in per_day.items()],
            "shortlist_rate": _pct(sum(stages.get(s, 0) for s in IN_PROCESS), with_job),
            "avg_score": round(avg[0]["avg"], 1) if avg else None,
            "talent_pool": await db.hr_candidates.count_documents({"in_talent_pool": True}),
            "matches_waiting": await db.hr_job_matches.count_documents({"status": "suggested"}),
            "employees": {"active": await db.hr_employees.count_documents({"status": "active", "kind": "employee"}), "interns": await db.hr_employees.count_documents({"status": "active", "kind": "intern"}),
                          "left": await db.hr_employees.count_documents({"status": "left"}), "posts": await db.hr_posts.count_documents({"active": True})},
        }
    return out
