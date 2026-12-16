"""Analytics Dashboard API - Aggregated metrics for Reports & Analytics Dashboard."""
from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from datetime import datetime, timezone, timedelta
from database import db
from helpers.task_access import norm_status   # Tasks phase 1 — old task statuses read as the new 4-step ones

router = APIRouter(prefix="/api/analytics", tags=["Analytics Dashboard"])


def _now():
    return datetime.now(timezone.utc).isoformat()


@router.get("/dashboard")
async def analytics_dashboard(branch_id: Optional[str] = Query(None)):
    """Return aggregated metrics for the admin analytics dashboard."""

    branch_filter = {}
    if branch_id:
        branch_filter["branch_id"] = branch_id

    # ── Overview counts ──
    total_employees = await db.users.count_documents({"is_active": {"$ne": False}})
    total_branches = await db.branches.count_documents({})
    total_forms = await db.forms.count_documents({"status": "published"})

    # ── Tasks ──
    task_match = {**branch_filter} if branch_filter else {}
    all_tasks = await db.tasks.find(task_match, {"_id": 0, "status": 1, "priority": 1, "category": 1, "due_date": 1, "assigned_to": 1, "branch_id": 1, "created_at": 1, "completed_at": 1}).to_list(10000)
    today = _now()[:10]
    task_total = len(all_tasks)
    task_by_status = {}
    task_by_priority = {}
    task_by_category = {}
    task_overdue = 0
    for t in all_tasks:
        s = norm_status(t.get("status"))
        task_by_status[s] = task_by_status.get(s, 0) + 1
        p = t.get("priority", "medium")
        task_by_priority[p] = task_by_priority.get(p, 0) + 1
        cat = t.get("category", "general")
        task_by_category[cat] = task_by_category.get(cat, 0) + 1
        if t.get("due_date") and t["due_date"] < today and s not in ("done", "cancelled"):
            task_overdue += 1
    task_approved = task_by_status.get("done", 0)
    task_completion_rate = round((task_approved / task_total * 100) if task_total > 0 else 0, 1)

    # Top assignees
    assignee_map = {}
    for t in all_tasks:
        aid = t.get("assigned_to", "")
        if isinstance(aid, list):
            aid = aid[0] if aid else ""
        if not aid:
            continue
        if aid not in assignee_map:
            assignee_map[aid] = {"total": 0, "approved": 0}
        assignee_map[aid]["total"] += 1
        if norm_status(t.get("status")) == "done":
            assignee_map[aid]["approved"] += 1

    top_assignees = []
    for eid, data in sorted(assignee_map.items(), key=lambda x: x[1]["approved"], reverse=True)[:10]:
        emp = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "department": 1, "branch_name": 1})
        top_assignees.append({
            "employee_id": eid,
            "name": emp.get("name", eid) if emp else eid,
            "department": emp.get("department", "") if emp else "",
            "branch": emp.get("branch_name", "") if emp else "",
            "total": data["total"],
            "approved": data["approved"],
            "rate": round((data["approved"] / data["total"] * 100) if data["total"] > 0 else 0, 1)
        })

    # ── CRM ──
    crm_leads = await db.crm_leads.find({}, {"_id": 0, "stage": 1, "priority": 1, "source": 1, "estimated_value": 1, "branch": 1}).to_list(5000)
    crm_total = len(crm_leads)
    crm_by_stage = {}
    crm_by_source = {}
    crm_total_value = 0
    crm_won_value = 0
    for l in crm_leads:
        stage = l.get("stage", "new")
        crm_by_stage[stage] = crm_by_stage.get(stage, 0) + 1
        src = l.get("source", "other")
        crm_by_source[src] = crm_by_source.get(src, 0) + 1
        val = l.get("estimated_value", 0) or 0
        crm_total_value += val
        if stage == "won":
            crm_won_value += val
    crm_contacts_count = await db.crm_contacts.count_documents({})
    crm_conversion = round((crm_by_stage.get("won", 0) / crm_total * 100) if crm_total > 0 else 0, 1)

    # ── Tickets ──
    ticket_total = await db.tickets.count_documents({})
    ticket_open = await db.tickets.count_documents({"status": {"$in": ["open", "in_progress", "pending"]}})
    ticket_resolved = await db.tickets.count_documents({"status": {"$in": ["resolved", "closed"]}})

    # ── Branch Ranking ──
    branches = await db.branches.find({}, {"_id": 0}).to_list(100)
    branch_rankings = []
    for br in branches:
        bid = br.get("branch_id", "")
        bname = br.get("name", bid)
        # Tasks for this branch
        br_tasks = [t for t in all_tasks if t.get("branch_id") == bid]
        br_total = len(br_tasks)
        br_approved = sum(1 for t in br_tasks if norm_status(t.get("status")) == "done")
        br_task_rate = round((br_approved / br_total * 100) if br_total > 0 else 0, 1)
        # CRM for this branch
        br_leads = [l for l in crm_leads if l.get("branch") == bid or l.get("branch") == bname]
        br_lead_won = sum(1 for l in br_leads if l.get("stage") == "won")
        br_lead_rate = round((br_lead_won / len(br_leads) * 100) if br_leads else 0, 1)
        # Composite score (task 60% + CRM 40%)
        composite = round(br_task_rate * 0.6 + br_lead_rate * 0.4, 1)
        branch_rankings.append({
            "branch_id": bid,
            "name": bname,
            "task_total": br_total,
            "task_approved": br_approved,
            "task_rate": br_task_rate,
            "lead_total": len(br_leads),
            "lead_won": br_lead_won,
            "lead_rate": br_lead_rate,
            "composite_score": composite,
        })
    branch_rankings.sort(key=lambda x: x["composite_score"], reverse=True)

    return {
        "overview": {
            "total_employees": total_employees,
            "total_branches": total_branches,
            "total_forms": total_forms,
            "total_tasks": task_total,
            "total_tickets": ticket_total,
            "total_crm_leads": crm_total,
        },
        "tasks": {
            "total": task_total,
            "by_status": task_by_status,
            "by_priority": task_by_priority,
            "by_category": task_by_category,
            "overdue": task_overdue,
            "completion_rate": task_completion_rate,
            "top_assignees": top_assignees,
        },
        "crm": {
            "total_leads": crm_total,
            "total_contacts": crm_contacts_count,
            "by_stage": crm_by_stage,
            "by_source": crm_by_source,
            "pipeline_value": crm_total_value,
            "won_value": crm_won_value,
            "conversion_rate": crm_conversion,
        },
        "tickets": {
            "total": ticket_total,
            "open": ticket_open,
            "resolved": ticket_resolved,
        },
        "branch_rankings": branch_rankings,
    }


@router.get("/branch/{branch_id}")
async def branch_drilldown(branch_id: str, employee_id: Optional[str] = Query(None)):
    """Detailed analytics for a specific branch. Branch-scoped (v213.143):
    directors/managers can only drill into branches they are allowed to see."""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    _allowed = await get_user_allowed_branches(db, employee_id)
    if _allowed is not None and normalize_branch(branch_id) not in set(_allowed):
        raise HTTPException(status_code=403, detail="You do not have access to this branch")
    branch = await db.branches.find_one({"branch_id": branch_id}, {"_id": 0})
    branch_name = branch.get("name", branch_id) if branch else branch_id

    # Tasks for this branch
    tasks = await db.tasks.find({"branch_id": branch_id}, {"_id": 0, "task_id": 1, "title": 1, "status": 1, "priority": 1, "category": 1, "assigned_to": 1, "due_date": 1, "created_at": 1, "completed_at": 1}).to_list(1000)
    today = _now()[:10]
    by_status = {}
    overdue = 0
    for t in tasks:
        s = norm_status(t.get("status"))
        by_status[s] = by_status.get(s, 0) + 1
        if t.get("due_date") and t["due_date"] < today and s not in ("done", "cancelled"):
            overdue += 1
    approved = by_status.get("done", 0)
    task_rate = round((approved / len(tasks) * 100) if tasks else 0, 1)

    # Recent tasks (last 10)
    recent_tasks = sorted(tasks, key=lambda t: t.get("created_at", ""), reverse=True)[:10]
    for rt in recent_tasks:
        emp = await db.users.find_one({"employee_id": rt.get("assigned_to")}, {"_id": 0, "name": 1})
        rt["assigned_to_name"] = emp.get("name", rt.get("assigned_to", "")) if emp else rt.get("assigned_to", "")

    # CRM leads for this branch
    leads = await db.crm_leads.find({"$or": [{"branch": branch_id}, {"branch": branch_name}]}, {"_id": 0, "lead_id": 1, "title": 1, "stage": 1, "priority": 1, "contact_name": 1, "estimated_value": 1, "created_at": 1}).to_list(500)
    lead_by_stage = {}
    for l in leads:
        stage = l.get("stage", "new")
        lead_by_stage[stage] = lead_by_stage.get(stage, 0) + 1

    # CRM contacts for this branch
    contacts_count = await db.crm_contacts.count_documents({"branch": {"$in": [branch_id, branch_name]}})

    # Employees in this branch
    employees = await db.users.find({"$or": [{"branch_id": branch_id}, {"branch_name": branch_name}], "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "designation": 1}).to_list(500)

    # Per-employee task stats
    emp_stats = []
    for emp in employees:
        eid = emp["employee_id"]
        emp_tasks = [t for t in tasks if t.get("assigned_to") == eid]
        emp_approved = sum(1 for t in emp_tasks if norm_status(t.get("status")) == "done")
        emp_stats.append({
            "employee_id": eid,
            "name": emp.get("name", eid),
            "department": emp.get("department", ""),
            "designation": emp.get("designation", ""),
            "total_tasks": len(emp_tasks),
            "approved": emp_approved,
            "rate": round((emp_approved / len(emp_tasks) * 100) if emp_tasks else 0, 1),
        })
    emp_stats.sort(key=lambda x: x["approved"], reverse=True)

    return {
        "branch_id": branch_id,
        "branch_name": branch_name,
        "tasks": {
            "total": len(tasks),
            "by_status": by_status,
            "overdue": overdue,
            "completion_rate": task_rate,
            "recent": recent_tasks,
        },
        "crm": {
            "total_leads": len(leads),
            "by_stage": lead_by_stage,
            "contacts": contacts_count,
            "recent_leads": sorted(leads, key=lambda l: l.get("created_at", ""), reverse=True)[:5],
        },
        "employees": {
            "total": len(employees),
            "stats": emp_stats[:20],
        },
    }


@router.get("/employee/{employee_id}")
async def employee_drilldown(employee_id: str):
    """Detailed analytics for a specific employee."""
    emp = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "designation": 1, "branch_name": 1, "branch_id": 1, "phone": 1, "email": 1})
    if not emp:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Employee not found")

    # All tasks assigned to this employee
    tasks = await db.tasks.find({"assigned_to": employee_id}, {"_id": 0, "task_id": 1, "title": 1, "status": 1, "priority": 1, "category": 1, "assigned_by": 1, "due_date": 1, "created_at": 1, "accepted_at": 1, "completed_at": 1}).to_list(500)
    today = _now()[:10]
    by_status = {}
    by_priority = {}
    overdue = 0
    completed_times = []
    for t in tasks:
        s = norm_status(t.get("status"))
        by_status[s] = by_status.get(s, 0) + 1
        p = t.get("priority", "medium")
        by_priority[p] = by_priority.get(p, 0) + 1
        if t.get("due_date") and t["due_date"] < today and s not in ("done", "cancelled"):
            overdue += 1
        if t.get("completed_at") and t.get("created_at"):
            try:
                from datetime import datetime as dt
                created = dt.fromisoformat(t["created_at"].replace("Z", "+00:00"))
                completed = dt.fromisoformat(t["completed_at"].replace("Z", "+00:00"))
                days = (completed - created).total_seconds() / 86400
                completed_times.append(round(days, 1))
            except Exception:
                pass

    approved = by_status.get("done", 0)
    total = len(tasks)
    completion_rate = round((approved / total * 100) if total > 0 else 0, 1)
    accepted = sum(1 for t in tasks if t.get("accepted_at"))
    acceptance_rate = round((accepted / total * 100) if total > 0 else 0, 1)
    avg_completion_days = round(sum(completed_times) / len(completed_times), 1) if completed_times else None

    # Resolve assigner names for recent tasks
    recent_tasks = sorted(tasks, key=lambda t: t.get("created_at", ""), reverse=True)[:15]
    for rt in recent_tasks:
        assigner = await db.users.find_one({"employee_id": rt.get("assigned_by")}, {"_id": 0, "name": 1})
        rt["assigned_by_name"] = assigner.get("name", rt.get("assigned_by", "")) if assigner else rt.get("assigned_by", "")

    return {
        "employee": emp,
        "tasks": {
            "total": total,
            "by_status": by_status,
            "by_priority": by_priority,
            "overdue": overdue,
            "completion_rate": completion_rate,
            "acceptance_rate": acceptance_rate,
            "avg_completion_days": avg_completion_days,
            "timeline": recent_tasks,
        },
    }
