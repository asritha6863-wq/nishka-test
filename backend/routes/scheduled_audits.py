"""
Scheduled Permission Audits — background worker + API.

Stores scheduled audit jobs in `scheduled_permission_audits` collection. A
background loop checks every minute for due jobs, generates a consolidated
PDF audit (one section per employee in the selected roles), and emails it.
"""
from fastapi import APIRouter, HTTPException
from typing import List, Optional
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field
import asyncio
import io
import uuid
import logging
import calendar

from database import db
from routes.scheduled_reports import _send_email_with_pdf
from helpers.permissions import DEFAULT_RBAC_PERMISSIONS

router = APIRouter(prefix="/api/permission-audits", tags=["Scheduled Permission Audits"])
logger = logging.getLogger(__name__)

COL = "scheduled_permission_audits"
UAE_OFFSET = timedelta(hours=4)

# Parent modules + sub-modules — mirrors the frontend Role vs Override diff view
_MODULE_TREE = [
    {"key": "sales_dashboard", "label": "Sales Dashboard", "subs": []},
    {"key": "forms", "label": "Forms & Approvals", "subs": []},
    {"key": "form_assignments", "label": "Form Assignments", "subs": []},
    {"key": "responses", "label": "Responses", "subs": []},
    {"key": "employees", "label": "HR & Team", "subs": [
        {"key": "hr_employee_directory", "label": "Employee Directory"},
        {"key": "hr_departments", "label": "Departments"},
        {"key": "hr_create_employee", "label": "Create Employee"},
        {"key": "hr_forms", "label": "Forms Management"},
    ]},
    {"key": "departments", "label": "Departments", "subs": []},
    {"key": "branches", "label": "Branches", "subs": []},
    {"key": "sop", "label": "SOP", "subs": [
        {"key": "sop_library", "label": "SOP Library"},
        {"key": "sop_daily", "label": "Daily SOP Checklist"},
        {"key": "sop_generate", "label": "Generate / Create SOP"},
    ]},
    {"key": "incentives", "label": "Incentives", "subs": []},
    {"key": "attendance", "label": "Attendance", "subs": []},
    {"key": "task_management", "label": "Task Management", "subs": [
        {"key": "task_my_tasks", "label": "My Tasks"},
        {"key": "task_assign", "label": "Assign Tasks"},
        {"key": "task_all", "label": "All Tasks"},
    ]},
    {"key": "helpdesk", "label": "Helpdesk", "subs": [
        {"key": "helpdesk_my_tickets", "label": "My Tickets"},
        {"key": "helpdesk_pending", "label": "Pending Approval"},
        {"key": "helpdesk_it_queue", "label": "IT Queue"},
        {"key": "helpdesk_all", "label": "All Tickets"},
    ]},
    {"key": "appraisals", "label": "Appraisals", "subs": [
        {"key": "appraisals_self", "label": "Self Appraisals"},
        {"key": "appraisals_manager", "label": "Manager Reviews"},
        {"key": "appraisals_director", "label": "Director Reviews"},
    ]},
    {"key": "quarterly_reviews", "label": "Quarterly Reviews", "subs": []},
    {"key": "workflows", "label": "Workflows", "subs": []},
    {"key": "sales_reports", "label": "Reports", "subs": [
        {"key": "reports_store_ranking", "label": "Store Ranking"},
        {"key": "reports_consolidated", "label": "Consolidated Report"},
        {"key": "reports_hr_completed", "label": "HR Completed Reviews"},
        {"key": "reports_task_compliance", "label": "Task Compliance"},
    ]},
    {"key": "incidents", "label": "Incidents", "subs": []},
    {"key": "walk_ins", "label": "Walk-Ins Tracker", "subs": []},
    {"key": "crm", "label": "CRM", "subs": []},
    {"key": "user_management", "label": "User Management", "subs": []},
    {"key": "roles_permissions", "label": "Roles & Permissions", "subs": []},
]


# ============ MODELS ============

class ScheduleAuditRequest(BaseModel):
    roles: List[str] = Field(..., description="Roles to audit, e.g. ['director','coo']")
    recipient_employee_ids: Optional[List[str]] = None
    recipient_emails: Optional[List[str]] = None
    scheduled_at_uae: Optional[str] = Field(None, description="UAE local time 'YYYY-MM-DD HH:MM'")
    scheduled_at_utc: Optional[str] = None
    recurrence: str = Field("monthly", description="once | monthly")
    recurrence_day_of_month: Optional[int] = Field(1, description="1-31, clamped to last day")
    label: Optional[str] = None
    note: Optional[str] = None


# ============ PERMISSION DIFF HELPERS ============

async def _compute_effective_for(user: dict) -> dict:
    """Compute role_defaults + override + effective + has_override for one user."""
    role = (user.get("role") or "employee").lower()
    override = await db.user_rbac_overrides.find_one({"employee_id": user["employee_id"]}, {"_id": 0})
    role_defaults = dict(DEFAULT_RBAC_PERMISSIONS.get(role, {}))
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved and saved.get("permissions"):
        for mod, perms in saved["permissions"].items():
            if isinstance(perms, dict):
                role_defaults[mod] = [k for k, v in perms.items() if v]
            elif isinstance(perms, list):
                role_defaults[mod] = perms
            else:
                role_defaults[mod] = []
    override_perms = (override or {}).get("permissions", {})
    effective = {}
    all_mods = set(list(role_defaults.keys()) + list(override_perms.keys()))
    for mod in all_mods:
        if mod in override_perms:
            effective[mod] = override_perms[mod]
        else:
            effective[mod] = role_defaults.get(mod, [])
    return {
        "role_defaults": role_defaults,
        "override_permissions": override_perms,
        "effective_permissions": effective,
        "has_override": bool(override and "permissions" in override),
    }


def _classify(role_acts: list, eff_acts: list, has_override_key: bool) -> str:
    role_set, eff_set = set(role_acts or []), set(eff_acts or [])
    if not has_override_key:
        return "none" if not role_set else "inherited"
    if not eff_set and role_set: return "removed"
    if not role_set and eff_set: return "added"
    if role_set == eff_set:
        return "none" if not role_set else "inherited"
    return "partial"


def _build_enriched(data: dict) -> List[dict]:
    overrides = data["override_permissions"]
    role_defaults = data["role_defaults"]
    effective = data["effective_permissions"]
    rows = []
    for mod in _MODULE_TREE:
        rows.append({"key": mod["key"], "label": mod["label"], "parent": "", "is_sub": False})
        for sub in mod.get("subs", []):
            rows.append({"key": sub["key"], "label": sub["label"], "parent": mod["label"], "is_sub": True})
    enriched = []
    for r in rows:
        role_acts = role_defaults.get(r["key"], [])
        eff_acts = effective.get(r["key"], [])
        has_key = r["key"] in overrides
        status = _classify(role_acts, eff_acts, has_key)
        enriched.append({**r, "role_acts": role_acts, "eff_acts": eff_acts, "status": status})
    return enriched


# ============ PDF BUILDER ============

def _build_pdf(users_data: List[dict], roles: List[str], label: str) -> bytes:
    """Build the consolidated audit PDF using reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, KeepTogether
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_CENTER

    status_colors = {
        "inherited": colors.HexColor("#10B981"),
        "added": colors.HexColor("#F59E0B"),
        "removed": colors.HexColor("#EF4444"),
        "partial": colors.HexColor("#7C3AED"),
        "none": colors.HexColor("#9CA3AF"),
    }
    status_label = {"inherited": "FROM ROLE", "added": "ADDED", "removed": "REMOVED", "partial": "PARTIAL", "none": "—"}

    styles = getSampleStyleSheet()
    h_style = ParagraphStyle("h", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#C04365"), spaceAfter=4)
    h2_style = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#1E293B"), spaceBefore=10, spaceAfter=4)
    small = ParagraphStyle("s", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#6B7280"))
    emp_style = ParagraphStyle("emp", parent=styles["Normal"], fontSize=10, spaceAfter=4)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14*mm, rightMargin=14*mm, topMargin=14*mm, bottomMargin=14*mm)
    story = []

    now = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%d/%m/%Y %H:%M")

    # Aggregate
    agg = {"inherited": 0, "added": 0, "removed": 0, "partial": 0, "with_overrides": 0}
    per_user = []
    for u in users_data:
        enriched = _build_enriched(u)
        counts = {"inherited": 0, "added": 0, "removed": 0, "partial": 0}
        for r in enriched:
            if r["status"] in counts:
                counts[r["status"]] += 1
        for k in counts:
            agg[k] += counts[k]
        if u.get("has_override"):
            agg["with_overrides"] += 1
        per_user.append({"user": u, "enriched": enriched, "counts": counts})

    # ── Cover ──
    story.append(Paragraph("Nishka One — Permission Audit", h_style))
    story.append(Paragraph(
        f"<b>Roles:</b> {', '.join(r.upper() for r in roles)} &nbsp;|&nbsp; "
        f"<b>Employees:</b> {len(users_data)} &nbsp;|&nbsp; "
        f"<b>Label:</b> {label} &nbsp;|&nbsp; "
        f"<b>Generated:</b> {now} UAE", small))
    story.append(Spacer(1, 6*mm))

    # Summary stat strip
    stat_data = [[
        Paragraph(f"<b><font size=14 color='#10B981'>{agg['inherited']}</font></b><br/><font size=8 color='#6B7280'>FROM ROLE</font>", emp_style),
        Paragraph(f"<b><font size=14 color='#F59E0B'>{agg['added']}</font></b><br/><font size=8 color='#6B7280'>ADDED</font>", emp_style),
        Paragraph(f"<b><font size=14 color='#EF4444'>{agg['removed']}</font></b><br/><font size=8 color='#6B7280'>REMOVED</font>", emp_style),
        Paragraph(f"<b><font size=14 color='#7C3AED'>{agg['partial']}</font></b><br/><font size=8 color='#6B7280'>PARTIAL</font>", emp_style),
        Paragraph(f"<b><font size=14 color='#3B82F6'>{agg['with_overrides']}</font></b><br/><font size=8 color='#6B7280'>WITH OVERRIDES</font>", emp_style),
    ]]
    t = Table(stat_data, colWidths=[36*mm]*5, rowHeights=[18*mm])
    t.setStyle(TableStyle([
        ("BOX", (0,0), (-1,-1), 0.5, colors.HexColor("#E5E7EB")),
        ("INNERGRID", (0,0), (-1,-1), 0.5, colors.HexColor("#E5E7EB")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#F9FAFB")),
    ]))
    story.append(t)
    story.append(Spacer(1, 6*mm))

    # Summary table — all employees at-a-glance
    story.append(Paragraph("<b>Summary — All Employees</b>", h2_style))
    head = ["Employee", "Role", "Overrides?", "Role", "Added", "Removed", "Partial"]
    tbl_data = [head]
    for pu in per_user:
        u = pu["user"]; c = pu["counts"]
        tbl_data.append([
            Paragraph(f"<b>{u.get('name','')}</b> <font color='#9CA3AF'>({u.get('employee_id','')})</font>", small),
            (u.get("role") or "").upper(),
            "YES" if u.get("has_override") else "No",
            str(c["inherited"]), str(c["added"]), str(c["removed"]), str(c["partial"]),
        ])
    summary_tbl = Table(tbl_data, colWidths=[60*mm, 22*mm, 20*mm, 15*mm, 15*mm, 18*mm, 15*mm], repeatRows=1)
    summary_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#F9FAFB")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.HexColor("#374151")),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#E5E7EB")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (3,1), (-1,-1), "RIGHT"),
    ]))
    story.append(summary_tbl)
    story.append(PageBreak())

    # Per-employee detail
    for pu in per_user:
        u = pu["user"]; c = pu["counts"]
        interesting = [r for r in pu["enriched"] if r["status"] != "none"]
        hdr = Paragraph(
            f"<b>{u.get('name','')}</b> <font color='#6B7280'>({u.get('employee_id','')})</font> &nbsp;"
            f"<font color='#fff' backcolor='#6B7280'> {(u.get('role') or '').upper()} </font> &nbsp;"
            f"<font color='{'#F59E0B' if u.get('has_override') else '#10B981'}'><b>"
            f"{'HAS OVERRIDES' if u.get('has_override') else 'ROLE DEFAULTS ONLY'}</b></font> &nbsp;"
            f"<font color='#10B981'>•{c['inherited']} role</font> "
            f"<font color='#F59E0B'>•+{c['added']} added</font> "
            f"<font color='#EF4444'>•-{c['removed']} removed</font> "
            f"<font color='#7C3AED'>•{c['partial']} partial</font>",
            emp_style)
        story.append(hdr)

        if not interesting:
            story.append(Paragraph("<i>No permissions granted at role or override level.</i>", small))
        else:
            body = [["Module", "Status", "Role Grants", "Effective"]]
            for r in interesting:
                label_cell = (("    ↳ " if r["is_sub"] else "") + r["label"] + (f"  ({r['parent']})" if r["is_sub"] else ""))
                body.append([
                    label_cell,
                    status_label.get(r["status"], r["status"]),
                    ", ".join(r["role_acts"]) or "—",
                    ", ".join(r["eff_acts"]) or "—",
                ])
            detail_tbl = Table(body, colWidths=[70*mm, 22*mm, 45*mm, 45*mm], repeatRows=1)
            base_style = [
                ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#F9FAFB")),
                ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE", (0,0), (-1,-1), 7.5),
                ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#F0F0F0")),
                ("VALIGN", (0,0), (-1,-1), "TOP"),
                ("TEXTCOLOR", (0,0), (-1,0), colors.HexColor("#374151")),
            ]
            # Color-code the Status column rows
            for i, r in enumerate(interesting, start=1):
                base_style.append(("BACKGROUND", (1,i), (1,i), status_colors.get(r["status"], colors.grey)))
                base_style.append(("TEXTCOLOR", (1,i), (1,i), colors.white))
                base_style.append(("FONTNAME", (1,i), (1,i), "Helvetica-Bold"))
            detail_tbl.setStyle(TableStyle(base_style))
            story.append(detail_tbl)
        story.append(Spacer(1, 4*mm))

    # Footer
    story.append(Spacer(1, 6*mm))
    story.append(Paragraph(f"<i>Nishka One — Bulk Permission Audit • Generated {now} UAE</i>", small))

    doc.build(story)
    return buf.getvalue()


# ============ EMAIL RECIPIENT RESOLUTION ============

async def _resolve_recipients(job: dict) -> List[str]:
    emails = list(job.get("recipient_emails") or [])
    ids = job.get("recipient_employee_ids") or []
    if ids:
        async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "email": 1, "work_email": 1, "personal_email": 1}):
            e = u.get("email") or u.get("work_email") or u.get("personal_email")
            if e:
                emails.append(e)
    # Dedupe preserving order
    seen, out = set(), []
    for e in emails:
        if e and e not in seen:
            seen.add(e); out.append(e)
    return out


async def _build_and_send_audit(job: dict) -> dict:
    """Build the audit PDF and email it."""
    roles = [r.lower() for r in (job.get("roles") or [])]
    if not roles:
        return {"success": False, "error": "No roles specified"}

    # Fetch all users of those roles
    target_users = []
    async for u in db.users.find({"role": {"$in": roles}}, {"_id": 0}).sort("name", 1):
        target_users.append(u)

    if not target_users:
        return {"success": False, "error": f"No employees found for roles {roles}"}

    # Compute effective permissions for each
    users_data = []
    for u in target_users:
        eff = await _compute_effective_for(u)
        users_data.append({
            "employee_id": u.get("employee_id"),
            "name": u.get("name"),
            "role": (u.get("role") or "employee").lower(),
            "designation": u.get("designation"),
            **eff,
        })

    label = job.get("label") or (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%B %Y")
    pdf_bytes = await asyncio.to_thread(_build_pdf, users_data, roles, label)

    # Resolve recipients
    to_emails = await _resolve_recipients(job)
    if not to_emails:
        return {"success": False, "error": "No recipients resolved"}

    subject = f"Nishka Jewellery — Monthly Permission Audit ({label})"
    uae_now = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%d/%m/%Y %H:%M")
    html_body = f"""
    <div style="font-family:Arial,Helvetica,sans-serif;color:#111827">
      <p>Hello,</p>
      <p>Please find attached the scheduled permission audit for <b>{label}</b>.</p>
      <table style="border-collapse:collapse;margin:10px 0">
        <tr><td style="padding:4px 10px;color:#6B7280">Roles audited</td><td style="padding:4px 10px"><b>{', '.join(r.upper() for r in roles)}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Employees</td><td style="padding:4px 10px">{len(users_data)}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Generated</td><td style="padding:4px 10px">{uae_now} UAE</td></tr>
      </table>
      <p style="color:#6B7280;font-size:12px">This is an automated audit from Nishka One. Reply to this email if you notice any discrepancies.</p>
    </div>
    """
    filename = f"Permission_Audit_{label.replace(' ','_')}.pdf"
    return await _send_email_with_pdf(to_emails, subject, html_body, pdf_bytes, filename=filename)


# ============ BACKGROUND LOOP ============

_scheduler_task = None


def _next_monthly(prev_utc: datetime, dom: Optional[int]) -> datetime:
    y, m = prev_utc.year, prev_utc.month
    if m == 12:
        y, m = y + 1, 1
    else:
        m += 1
    day_limit = calendar.monthrange(y, m)[1]
    want = dom if dom else prev_utc.day
    return prev_utc.replace(year=y, month=m, day=min(want, day_limit))


async def _scheduler_loop():
    logger.info("Scheduled Audits: loop started (1-minute polling)")
    while True:
        try:
            now = datetime.now(timezone.utc).isoformat()
            cursor = db[COL].find({"status": "pending", "scheduled_at_utc": {"$lte": now}}, {"_id": 0})
            async for job in cursor:
                try:
                    upd = await db[COL].update_one(
                        {"id": job["id"], "status": "pending"},
                        {"$set": {"status": "running", "started_at": now}},
                    )
                    if upd.modified_count == 0:
                        continue
                    logger.info(f"Scheduled Audits: firing job {job.get('id')}")
                    result = await _build_and_send_audit(job)
                    await db[COL].update_one(
                        {"id": job["id"]},
                        {"$set": {
                            "status": "sent" if result.get("success") else "failed",
                            "finished_at": datetime.now(timezone.utc).isoformat(),
                            "result": result,
                        }},
                    )
                    logger.info(f"Scheduled Audits: job {job.get('id')} result={result}")

                    # Chain next occurrence for monthly
                    if result.get("success") and (job.get("recurrence") or "once").lower() == "monthly":
                        try:
                            prev_utc = datetime.fromisoformat(job["scheduled_at_utc"].replace("Z", "+00:00"))
                            next_utc = _next_monthly(prev_utc, job.get("recurrence_day_of_month"))
                            new_job = {k: v for k, v in job.items() if k not in ("id", "status", "started_at", "finished_at", "result", "created_at")}
                            new_job["id"] = str(uuid.uuid4())
                            new_job["status"] = "pending"
                            new_job["created_at"] = datetime.now(timezone.utc).isoformat()
                            new_job["scheduled_at_utc"] = next_utc.astimezone(timezone.utc).isoformat()
                            new_job["parent_job_id"] = job["id"]
                            await db[COL].insert_one(new_job.copy())
                            logger.info(f"Scheduled Audits: chained next monthly occurrence {new_job['id']} at {new_job['scheduled_at_utc']}")
                        except Exception as ce:
                            logger.warning(f"Scheduled Audits: failed to chain: {ce}")
                except Exception as je:
                    logger.error(f"Scheduled Audits: job {job.get('id')} error: {je}", exc_info=True)
                    await db[COL].update_one(
                        {"id": job["id"]},
                        {"$set": {
                            "status": "failed",
                            "finished_at": datetime.now(timezone.utc).isoformat(),
                            "result": {"success": False, "error": str(je)},
                        }},
                    )
        except Exception as loop_e:
            logger.error(f"Scheduled Audits loop error: {loop_e}", exc_info=True)
        await asyncio.sleep(60)


def start_scheduler():
    global _scheduler_task
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(_scheduler_loop())
        logger.info("Scheduled Audits: background task created")


# ============ API ============

@router.post("/schedule")
async def schedule_audit(req: ScheduleAuditRequest):
    job = req.dict()
    # Normalize roles
    job["roles"] = [r.lower() for r in (job["roles"] or [])]
    if not job["roles"]:
        raise HTTPException(400, detail="Provide at least one role to audit")

    # Convert UAE time to UTC if needed
    if not job.get("scheduled_at_utc") and job.get("scheduled_at_uae"):
        s = job["scheduled_at_uae"].replace("T", " ").strip()
        try:
            if len(s) <= 16:
                s += ":00"
            dt_uae = datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
        except Exception:
            raise HTTPException(400, detail="scheduled_at_uae must be 'YYYY-MM-DD HH:MM' (UAE local)")
        job["scheduled_at_utc"] = (dt_uae - UAE_OFFSET).replace(tzinfo=timezone.utc).isoformat()
    if not job.get("scheduled_at_utc"):
        raise HTTPException(400, detail="Provide scheduled_at_utc or scheduled_at_uae")

    job["id"] = str(uuid.uuid4())
    job["status"] = "pending"
    job["created_at"] = datetime.now(timezone.utc).isoformat()
    await db[COL].insert_one(job.copy())
    try:
        utc_dt = datetime.fromisoformat(job["scheduled_at_utc"].replace("Z", "+00:00"))
        uae_str = (utc_dt + UAE_OFFSET).strftime("%d/%m/%Y %H:%M")
    except Exception:
        uae_str = None
    return {"message": "Scheduled", "id": job["id"], "scheduled_at_utc": job["scheduled_at_utc"], "scheduled_at_uae": uae_str}


@router.get("/scheduled")
async def list_scheduled():
    out = []
    async for j in db[COL].find({}, {"_id": 0}).sort("scheduled_at_utc", -1):
        out.append(j)
    return {"jobs": out}


@router.delete("/scheduled/{job_id}")
async def cancel(job_id: str):
    res = await db[COL].update_one({"id": job_id, "status": "pending"}, {"$set": {"status": "cancelled"}})
    if res.modified_count == 0:
        raise HTTPException(404, detail="Job not found or already processed")
    return {"message": "Cancelled", "id": job_id}


@router.post("/scheduled/{job_id}/run-now")
async def run_now(job_id: str):
    """Manually trigger a scheduled audit immediately (for testing / dry-run)."""
    job = await db[COL].find_one({"id": job_id}, {"_id": 0})
    if not job:
        raise HTTPException(404, detail="Job not found")
    result = await _build_and_send_audit(job)
    await db[COL].update_one(
        {"id": job_id},
        {"$set": {
            "status": "sent" if result.get("success") else "failed",
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "result": result,
            "manual_trigger": True,
        }},
    )
    return result
