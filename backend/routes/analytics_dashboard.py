"""Analytics Dashboard API - Aggregated metrics for Reports & Analytics Dashboard."""
from fastapi import APIRouter, Query
from typing import Optional
from datetime import datetime, timezone, timedelta
from database import db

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
        s = t.get("status", "created")
        task_by_status[s] = task_by_status.get(s, 0) + 1
        p = t.get("priority", "medium")
        task_by_priority[p] = task_by_priority.get(p, 0) + 1
        cat = t.get("category", "general")
        task_by_category[cat] = task_by_category.get(cat, 0) + 1
        if t.get("due_date") and t["due_date"] < today and s not in ("approved", "cancelled"):
            task_overdue += 1
    task_approved = task_by_status.get("approved", 0)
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
        if t.get("status") == "approved":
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
        br_approved = sum(1 for t in br_tasks if t.get("status") == "approved")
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
