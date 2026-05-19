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
import os
from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"), override=False)

from database import db
from routes.scheduled_reports import _send_email_with_pdf
from helpers.permissions import DEFAULT_RBAC_PERMISSIONS

router = APIRouter(prefix="/api/permission-audits", tags=["Scheduled Permission Audits"])
logger = logging.getLogger(__name__)

COL = "scheduled_permission_audits"
UAE_OFFSET = timedelta(hours=4)

# v213.12 (19/05/2026): SMTP CIRCUIT BREAKER
# ----------------------------------------------------------------------
# Until 19/05/2026 the M365 SMTP credentials were broken, causing the
# Auto-reminder and Escalation jobs in this module to attempt 15+ failed
# logins per minute (every 5 seconds). Each attempt:
#   • Burned ~200ms of server CPU
#   • Logged a noisy 'SMTP authentication failed' line
#   • Could trigger M365's brute-force rate limiting and lock the mailbox
#
# This circuit breaker pauses all SMTP-sending jobs once 5 consecutive
# `success=False` results come back, and re-tries only every 30 minutes
# until a successful send (or until the breaker is manually reset). When
# it opens, a SINGLE warning log line is written instead of one per audit
# per scan — cutting the log noise from ~15/min to 1/30min.
class _SmtpCircuitBreaker:
    THRESHOLD = 5                # consecutive failures before opening
    COOLDOWN  = timedelta(minutes=30)

    def __init__(self) -> None:
        self.consecutive_failures = 0
        self.open_until: Optional[datetime] = None
        self.last_warning_logged_for: Optional[datetime] = None

    def is_open(self) -> bool:
        now = datetime.now(timezone.utc)
        if self.open_until and now < self.open_until:
            # Log ONCE per open window (not per call) so the operator sees
            # the state but the log doesn't drown.
            if self.last_warning_logged_for != self.open_until:
                mins_remaining = max(0, int((self.open_until - now).total_seconds() / 60))
                logger.warning(
                    f"[SMTP CB] Open — skipping {mins_remaining} more minute(s). "
                    f"Triggered by {self.consecutive_failures} consecutive failures. "
                    f"Will retry at {self.open_until.isoformat()}."
                )
                self.last_warning_logged_for = self.open_until
            return True
        return False

    def record_result(self, success: bool) -> None:
        if success:
            if self.consecutive_failures or self.open_until:
                logger.info(f"[SMTP CB] Closed — successful send after {self.consecutive_failures} failures.")
            self.consecutive_failures = 0
            self.open_until = None
            self.last_warning_logged_for = None
        else:
            self.consecutive_failures += 1
            if self.consecutive_failures >= self.THRESHOLD and not self.open_until:
                self.open_until = datetime.now(timezone.utc) + self.COOLDOWN
                logger.warning(
                    f"[SMTP CB] OPENED after {self.consecutive_failures} consecutive failures. "
                    f"Cooldown {self.COOLDOWN}, will retry at {self.open_until.isoformat()}."
                )

    def manual_reset(self) -> dict:
        prev = self.consecutive_failures
        self.consecutive_failures = 0
        self.open_until = None
        self.last_warning_logged_for = None
        logger.info(f"[SMTP CB] Manually reset (was {prev} failures).")
        return {"reset": True, "previous_failures": prev}

    def status(self) -> dict:
        now = datetime.now(timezone.utc)
        return {
            "open": bool(self.open_until and now < self.open_until),
            "consecutive_failures": self.consecutive_failures,
            "open_until": self.open_until.isoformat() if self.open_until else None,
            "cooldown_seconds": int(self.COOLDOWN.total_seconds()),
            "threshold": self.THRESHOLD,
        }


_smtp_cb = _SmtpCircuitBreaker()


# v213.12: tiny admin endpoints to monitor + manually reset the SMTP
# circuit breaker. The reset endpoint is useful right after you fix
# the M365 credentials — you can force-close the breaker instead of
# waiting up to 30 minutes for the next automatic retry.

@router.get("/smtp-circuit-breaker")
async def smtp_cb_status():
    """Returns the current SMTP circuit breaker state (open/closed,
    failure count, cooldown remaining)."""
    return _smtp_cb.status()


@router.post("/smtp-circuit-breaker/reset")
async def smtp_cb_reset():
    """Manually close the SMTP circuit breaker — call this immediately
    after fixing the M365 SMTP credentials so the next scheduler tick
    will attempt sends again (rather than waiting for the cooldown)."""
    return _smtp_cb.manual_reset()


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


class MassRevokeRequest(BaseModel):
    role: str = Field(..., description="Target role, e.g. 'director'")
    module: str = Field(..., description="Module key to revoke, e.g. 'crm'")
    employee_ids: List[str] = Field(..., description="Specific employees to strip access from")
    reason: Optional[str] = Field(None, description="Why the revoke was issued (for the audit log)")
    actor_employee_id: Optional[str] = Field(None, description="Admin employee_id performing the action")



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

def _build_pdf(users_data: List[dict], roles: List[str], label: str, signoff_url: Optional[str] = None, audit_ref: Optional[str] = None) -> bytes:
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

    # Compliance Sign-off block
    if signoff_url and audit_ref:
        story.append(Spacer(1, 8*mm))
        signoff_data = [[
            Paragraph(
                f"<b><font size=11 color='#C04365'>COMPLIANCE SIGN-OFF REQUIRED</font></b><br/>"
                f"<font size=9 color='#374151'>Audit ref: <b>{audit_ref}</b></font><br/><br/>"
                f"<font size=9 color='#374151'>I, the reviewer, confirm I have reviewed this permission audit and accept the current access matrix.</font><br/><br/>"
                f"<font size=8 color='#6B7280'>Reviewer name: __________________________________________</font><br/><br/>"
                f"<font size=8 color='#6B7280'>Signature: __________________________ &nbsp; Date: ____/____/________</font><br/><br/>"
                f"<font size=9 color='#1E293B'>► Or sign off digitally (timestamped, no PDF printing needed):<br/>"
                f"<font color='#C04365'><b>{signoff_url}</b></font></font>",
                small)
        ]]
        signoff_tbl = Table(signoff_data, colWidths=[172*mm])
        signoff_tbl.setStyle(TableStyle([
            ("BOX", (0,0), (-1,-1), 1.5, colors.HexColor("#C04365")),
            ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#FDF2F4")),
            ("LEFTPADDING", (0,0), (-1,-1), 12),
            ("RIGHTPADDING", (0,0), (-1,-1), 12),
            ("TOPPADDING", (0,0), (-1,-1), 10),
            ("BOTTOMPADDING", (0,0), (-1,-1), 12),
        ]))
        story.append(signoff_tbl)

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

    # Create signoff record — unique token acts as bearer for public sign-off page
    import os as _os
    signoff_token = uuid.uuid4().hex
    audit_ref = "AUDIT-" + (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%Y%m") + "-" + signoff_token[:6].upper()
    public_base = _os.environ.get("PUBLIC_BASE_URL") or _os.environ.get("REACT_APP_BACKEND_URL") or ""
    signoff_url = f"{public_base}/api/permission-audits/signoff/{signoff_token}"

    await db.audit_signoffs.insert_one({
        "token": signoff_token,
        "audit_ref": audit_ref,
        "job_id": job.get("id"),
        "label": label,
        "roles": roles,
        "employee_count": len(users_data),
        "recipients": await _resolve_recipients(job),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
        "signed_by_name": None,
        "signed_by_email": None,
        "signed_at": None,
        "signed_from_ip": None,
        # Compact permissions snapshot for month-over-month diff
        "permissions_snapshot": [
            {
                "employee_id": u["employee_id"],
                "name": u.get("name"),
                "role": u.get("role"),
                "effective": u.get("effective_permissions", {}),
            } for u in users_data
        ],
    })

    pdf_bytes = await asyncio.to_thread(_build_pdf, users_data, roles, label, signoff_url, audit_ref)

    # ── Archive the PDF to object storage (UAE 5-year retention compliance) ──
    try:
        from helpers.object_storage import put_object
        ym = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%Y/%m")
        storage_path = f"nishka-one/audits/{ym}/{audit_ref}.pdf"
        result = await asyncio.to_thread(put_object, storage_path, pdf_bytes, "application/pdf")
        if result and result.get("path"):
            await db.audit_signoffs.update_one(
                {"token": signoff_token},
                {"$set": {
                    "storage_path": result["path"],
                    "storage_size": result.get("size"),
                    "storage_etag": result.get("etag"),
                }},
            )
            logger.info(f"Audit PDF archived: {result['path']} ({result.get('size')} bytes)")
    except Exception as e:
        logger.warning(f"Audit PDF archive failed (non-fatal): {e}")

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
        <tr><td style="padding:4px 10px;color:#6B7280">Audit Ref</td><td style="padding:4px 10px"><b>{audit_ref}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Roles audited</td><td style="padding:4px 10px"><b>{', '.join(r.upper() for r in roles)}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Employees</td><td style="padding:4px 10px">{len(users_data)}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Generated</td><td style="padding:4px 10px">{uae_now} UAE</td></tr>
      </table>
      <p style="margin:18px 0 8px"><b>Compliance sign-off required.</b> Please review the attached PDF and click the button below to record your digital sign-off (timestamped for audit trail).</p>
      <p style="margin:0 0 18px"><a href="{signoff_url}" style="display:inline-block;background:#C04365;color:#fff;text-decoration:none;padding:12px 22px;border-radius:6px;font-weight:700;font-size:14px">Review &amp; Sign Off</a></p>
      <p style="color:#6B7280;font-size:11px">If the button does not work, copy this URL into your browser:<br/><span style="color:#C04365;word-break:break-all">{signoff_url}</span></p>
      <p style="color:#6B7280;font-size:12px;margin-top:20px">This is an automated audit from Nishka One. Reply to this email if you notice any discrepancies.</p>
    </div>
    """
    filename = f"Permission_Audit_{label.replace(' ','_')}_{audit_ref}.pdf"
    result = await _send_email_with_pdf(to_emails, subject, html_body, pdf_bytes, filename=filename)
    if isinstance(result, dict):
        result["audit_ref"] = audit_ref
        result["signoff_token"] = signoff_token
        result["signoff_url"] = signoff_url
    return result


# ============ AUTO-REMINDER SETTINGS ============

SETTINGS_KEY = "audit_reminders"
ESCALATION_KEY = "audit_escalation"


class AutoReminderSettings(BaseModel):
    enabled: bool = False
    reminder_days: List[int] = Field(default_factory=lambda: [3, 7])


class EscalationSettings(BaseModel):
    enabled: bool = False
    escalation_day: int = 14
    default_escalator_employee_id: Optional[str] = None
    role_overrides: dict = Field(default_factory=dict)  # {"hr": "007", "director": "001"}


class ReviewTriggerSettings(BaseModel):
    enabled: bool = False
    threshold: int = 3
    window_months: int = 6
    notify_employee_ids: List[str] = Field(default_factory=list)


REVIEW_TRIGGERS_KEY = "audit_review_triggers"


async def _get_reminder_settings() -> dict:
    rec = await db.app_settings.find_one({"key": SETTINGS_KEY}, {"_id": 0})
    if not rec:
        return {"enabled": False, "reminder_days": [3, 7]}
    return {
        "enabled": bool(rec.get("enabled", False)),
        "reminder_days": sorted(set(int(d) for d in (rec.get("reminder_days") or [3, 7]) if int(d) > 0)),
    }


async def _send_auto_reminder(rec: dict, day_marker: int) -> dict:
    """Send an auto-reminder email for a pending sign-off. Dedup by day marker."""
    to_emails = rec.get("recipients") or []
    if not to_emails:
        return {"success": False, "error": "No recipients"}

    public_base = os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or ""
    signoff_url = f"{public_base}/api/permission-audits/signoff/{rec['token']}"
    audit_ref = rec.get("audit_ref", "")
    label = rec.get("label", "")
    uae_now = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%d/%m/%Y %H:%M")

    subject = f"[Auto-Reminder Day {day_marker}] Permission audit sign-off overdue — {audit_ref}"
    html_body = f"""
    <div style="font-family:Arial,Helvetica,sans-serif;color:#111827">
      <p><b style="color:#EF4444">Automated reminder (Day {day_marker}):</b> the permission audit <b>{audit_ref}</b> ({label}) is still awaiting compliance sign-off.</p>
      <table style="border-collapse:collapse;margin:10px 0">
        <tr><td style="padding:4px 10px;color:#6B7280">Audit Ref</td><td style="padding:4px 10px"><b>{audit_ref}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Roles</td><td style="padding:4px 10px">{', '.join(r.upper() for r in rec.get('roles', []))}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Employees</td><td style="padding:4px 10px">{rec.get('employee_count', 0)}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Days since generation</td><td style="padding:4px 10px"><b style="color:#EF4444">{day_marker}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Sent</td><td style="padding:4px 10px">{uae_now} UAE</td></tr>
      </table>
      <p style="margin:16px 0 8px">Click below to review and sign off:</p>
      <p style="margin:0 0 18px"><a href="{signoff_url}" style="display:inline-block;background:#C04365;color:#fff;text-decoration:none;padding:12px 22px;border-radius:6px;font-weight:700;font-size:14px">Review &amp; Sign Off</a></p>
      <p style="color:#6B7280;font-size:11px">Link: <span style="color:#C04365;word-break:break-all">{signoff_url}</span></p>
    </div>
    """
    from routes.scheduled_reports import _send_email
    result = await _send_email(to_emails, subject, html_body)
    if result.get("success"):
        await db.audit_signoffs.update_one(
            {"token": rec["token"]},
            {"$addToSet": {"auto_reminders_sent": day_marker},
             "$set": {"last_auto_reminder_at": datetime.now(timezone.utc).isoformat()},
             "$inc": {"reminder_count": 1}},
        )
    return result


async def _check_and_send_auto_reminders():
    """Scan pending sign-offs and send reminders for matching-age audits.

    v213.12: short-circuits when the SMTP circuit breaker is open, so we
    don't hammer Microsoft 365 with hundreds of failed logins per minute.
    """
    settings = await _get_reminder_settings()
    if not settings["enabled"] or not settings["reminder_days"]:
        return
    if _smtp_cb.is_open():
        return
    now = datetime.now(timezone.utc)
    cursor = db.audit_signoffs.find({"status": "pending"}, {"_id": 0})
    async for rec in cursor:
        try:
            gen = datetime.fromisoformat(rec["generated_at"].replace("Z", "+00:00"))
            age_days = (now - gen).days
            already_sent = set(rec.get("auto_reminders_sent") or [])
            for target in settings["reminder_days"]:
                if age_days >= target and target not in already_sent:
                    result = await _send_auto_reminder(rec, target)
                    _smtp_cb.record_result(bool(result.get("success")))
                    logger.info(f"Auto-reminder day={target} for {rec.get('audit_ref')}: {result}")
                    # If the breaker just opened, stop the rest of the scan.
                    if _smtp_cb.is_open():
                        return
                    break
        except Exception as e:
            logger.error(f"Auto-reminder error for {rec.get('audit_ref')}: {e}")


# ============ AUTO-REVIEW TRIGGERS ============

async def _get_review_trigger_settings() -> dict:
    rec = await db.app_settings.find_one({"key": REVIEW_TRIGGERS_KEY}, {"_id": 0})
    if not rec:
        return {"enabled": False, "threshold": 3, "window_months": 6, "notify_employee_ids": []}
    return {
        "enabled": bool(rec.get("enabled", False)),
        "threshold": int(rec.get("threshold", 3) or 3),
        "window_months": int(rec.get("window_months", 6) or 6),
        "notify_employee_ids": rec.get("notify_employee_ids") or [],
    }


async def _compute_churn_matrix(months: int) -> dict:
    """Shared churn computation used by heatmap endpoint + trigger scan."""
    from datetime import timedelta
    since = (datetime.now(timezone.utc) - timedelta(days=months * 31)).isoformat()
    snaps = []
    audit_refs = []
    async for a in db.audit_signoffs.find(
        {"generated_at": {"$gte": since}, "permissions_snapshot": {"$exists": True, "$ne": []}},
        {"_id": 0, "audit_ref": 1, "permissions_snapshot": 1},
    ).sort("generated_at", 1):
        snaps.append({e["employee_id"]: {"role": (e.get("role") or "").lower(), "effective": e.get("effective") or {}}
                      for e in a["permissions_snapshot"]})
        audit_refs.append(a.get("audit_ref"))

    churn = {}
    for i in range(1, len(snaps)):
        prev_map, cur_map = snaps[i - 1], snaps[i]
        for eid in set(prev_map.keys()) & set(cur_map.keys()):
            cur, prev = cur_map[eid], prev_map[eid]
            role = cur["role"] or prev["role"] or "employee"
            all_mods = set(cur["effective"].keys()) | set(prev["effective"].keys())
            for mod in all_mods:
                if set(cur["effective"].get(mod) or []) != set(prev["effective"].get(mod) or []):
                    churn.setdefault(role, {}).setdefault(mod, 0)
                    churn[role][mod] += 1
    return {"churn": churn, "audit_count": len(snaps), "audit_refs": audit_refs}


async def _check_and_fire_review_triggers():
    """Scan the heatmap and create HR tasks + notifications for cells ≥ threshold.

    Dedup key: (role, module, current_window_marker) — each window fires once per
    calendar month. `audit_review_triggers_fired` tracks what was already emitted.
    """
    settings = await _get_review_trigger_settings()
    if not settings["enabled"]:
        return
    churn_data = await _compute_churn_matrix(settings["window_months"])
    if churn_data["audit_count"] < 2:
        return

    threshold = settings["threshold"]
    notify_ids = settings["notify_employee_ids"] or []
    window_marker = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%Y-%m")

    fired = 0
    for role, mods in churn_data["churn"].items():
        for mod, cnt in mods.items():
            if cnt < threshold:
                continue
            dedup_key = f"{role}:{mod}:{window_marker}"
            existing = await db.audit_review_triggers_fired.find_one({"dedup_key": dedup_key}, {"_id": 0})
            if existing:
                continue

            trigger_id = uuid.uuid4().hex[:12]
            title = f"Permission Review: {role.upper()} × {mod}"
            message = f"{cnt} access changes in last {settings['window_months']} months (threshold {threshold}). Review access matrix for all {role.upper()} users on '{mod}' module."

            # Insert notifications for each HR/reviewer
            for rid in notify_ids:
                try:
                    await db.notifications.insert_one({
                        "notification_id": str(uuid.uuid4()),
                        "recipient_employee_id": rid,
                        "title": title,
                        "message": message,
                        "type": "audit_review_trigger",
                        "notification_type": "audit_review_trigger",
                        "reference_type": "audit_review_trigger",
                        "reference_id": trigger_id,
                        "priority": "high",
                        "is_read": False,
                        "created_at": datetime.utcnow(),
                    })
                except Exception as ne:
                    logger.warning(f"Notify fail for {rid}: {ne}")

            # Also create an HR task (lightweight, just log to a collection for UI)
            await db.audit_review_triggers_fired.insert_one({
                "trigger_id": trigger_id,
                "dedup_key": dedup_key,
                "role": role,
                "module": mod,
                "churn_count": cnt,
                "threshold": threshold,
                "window_months": settings["window_months"],
                "window_marker": window_marker,
                "notified_ids": notify_ids,
                "status": "pending",
                "fired_at": datetime.now(timezone.utc).isoformat(),
            })
            logger.info(f"Auto-Review Trigger fired: {dedup_key} → {cnt} changes, notified {len(notify_ids)} users")
            fired += 1

    if fired:
        logger.info(f"Auto-Review Triggers: fired {fired} new trigger(s) this scan")


# ============ ESCALATION ============

async def _get_escalation_settings() -> dict:
    rec = await db.app_settings.find_one({"key": ESCALATION_KEY}, {"_id": 0})
    if not rec:
        return {"enabled": False, "escalation_day": 14, "default_escalator_employee_id": None, "role_overrides": {}}
    return {
        "enabled": bool(rec.get("enabled", False)),
        "escalation_day": int(rec.get("escalation_day", 14) or 14),
        "default_escalator_employee_id": rec.get("default_escalator_employee_id"),
        "role_overrides": rec.get("role_overrides") or {},
    }


async def _resolve_escalators(roles: List[str], settings: dict) -> List[dict]:
    """Return list of {employee_id, name, email} for the audited roles.

    Per-role override wins; falls back to default escalator. Deduped by employee_id.
    """
    overrides = settings.get("role_overrides") or {}
    default_eid = settings.get("default_escalator_employee_id")
    seen = set()
    picked = []
    for role in roles or []:
        eid = overrides.get(role.lower()) or default_eid
        if not eid or eid in seen:
            continue
        seen.add(eid)
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1, "personal_email": 1})
        if not u:
            continue
        email = u.get("email") or u.get("work_email") or u.get("personal_email")
        if email:
            picked.append({"employee_id": u["employee_id"], "name": u.get("name"), "email": email})
    return picked


async def _send_escalation(rec: dict, settings: dict) -> dict:
    """Send an escalation email CC'ing the escalation contacts."""
    to_emails = rec.get("recipients") or []
    escalators = await _resolve_escalators(rec.get("roles") or [], settings)
    cc_emails = [e["email"] for e in escalators]
    if not cc_emails:
        return {"success": False, "error": "No escalators resolved"}

    public_base = os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or ""
    signoff_url = f"{public_base}/api/permission-audits/signoff/{rec['token']}"
    audit_ref = rec.get("audit_ref", "")
    label = rec.get("label", "")
    uae_now = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%d/%m/%Y %H:%M")
    try:
        gen = datetime.fromisoformat(rec["generated_at"].replace("Z", "+00:00"))
        age_days = (datetime.now(timezone.utc) - gen).days
    except Exception:
        age_days = 0

    esc_list = ", ".join(f"{e['name']} ({e['employee_id']})" for e in escalators) or "—"
    subject = f"[ESCALATED — {age_days}d overdue] Permission audit sign-off — {audit_ref}"
    html_body = f"""
    <div style="font-family:Arial,Helvetica,sans-serif;color:#111827">
      <div style="background:#FEE2E2;border-left:4px solid #EF4444;padding:14px 18px;border-radius:6px;margin-bottom:16px">
        <b style="color:#991B1B">⚠ ESCALATED</b> — this permission audit has been pending sign-off for <b>{age_days} days</b>, exceeding the escalation threshold. Senior stakeholders have been CC'd on this notice.
      </div>
      <p>Permission audit <b>{audit_ref}</b> ({label}) requires compliance sign-off.</p>
      <table style="border-collapse:collapse;margin:10px 0">
        <tr><td style="padding:4px 10px;color:#6B7280">Audit Ref</td><td style="padding:4px 10px"><b>{audit_ref}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Roles</td><td style="padding:4px 10px">{', '.join(r.upper() for r in rec.get('roles', []))}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Employees</td><td style="padding:4px 10px">{rec.get('employee_count', 0)}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Days overdue</td><td style="padding:4px 10px"><b style="color:#EF4444">{age_days}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Primary reviewer</td><td style="padding:4px 10px">{', '.join(to_emails)}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Escalated to</td><td style="padding:4px 10px"><b>{esc_list}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Escalation time</td><td style="padding:4px 10px">{uae_now} UAE</td></tr>
      </table>
      <p style="margin:16px 0 8px">Sign off:</p>
      <p style="margin:0 0 18px"><a href="{signoff_url}" style="display:inline-block;background:#C04365;color:#fff;text-decoration:none;padding:12px 22px;border-radius:6px;font-weight:700;font-size:14px">Review &amp; Sign Off</a></p>
      <p style="color:#6B7280;font-size:11px">Link: <span style="color:#C04365;word-break:break-all">{signoff_url}</span></p>
    </div>
    """
    from routes.scheduled_reports import _send_email
    # Send to primary recipients + cc to escalators
    all_emails = list(dict.fromkeys((to_emails or []) + cc_emails))
    result = await _send_email(all_emails, subject, html_body)
    if result.get("success"):
        await db.audit_signoffs.update_one(
            {"token": rec["token"]},
            {"$set": {
                "escalated_at": datetime.now(timezone.utc).isoformat(),
                "escalated_to": escalators,
                "escalated_age_days": age_days,
            }},
        )
    return result


async def _check_and_send_escalations():
    """Scan pending sign-offs and escalate any overdue.

    v213.12: same SMTP circuit breaker as `_check_and_send_auto_reminders`.
    """
    settings = await _get_escalation_settings()
    if not settings["enabled"]:
        return
    if _smtp_cb.is_open():
        return
    threshold = settings["escalation_day"]
    now = datetime.now(timezone.utc)
    cursor = db.audit_signoffs.find(
        {"status": "pending", "escalated_at": {"$exists": False}},
        {"_id": 0},
    )
    async for rec in cursor:
        try:
            gen = datetime.fromisoformat(rec["generated_at"].replace("Z", "+00:00"))
            age_days = (now - gen).days
            if age_days >= threshold:
                result = await _send_escalation(rec, settings)
                _smtp_cb.record_result(bool(result.get("success")))
                logger.info(f"Escalation for {rec.get('audit_ref')} (age={age_days}d): {result}")
                if _smtp_cb.is_open():
                    return
        except Exception as e:
            logger.error(f"Escalation error for {rec.get('audit_ref')}: {e}")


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

        # Auto-reminders for pending sign-offs (runs every poll cycle)
        try:
            await _check_and_send_auto_reminders()
        except Exception as ar_e:
            logger.error(f"Auto-reminder check error: {ar_e}", exc_info=True)

        # Escalation for overdue sign-offs
        try:
            await _check_and_send_escalations()
        except Exception as es_e:
            logger.error(f"Escalation check error: {es_e}", exc_info=True)

        # Auto-review triggers based on heatmap churn thresholds
        try:
            await _check_and_fire_review_triggers()
        except Exception as rt_e:
            logger.error(f"Review-trigger check error: {rt_e}", exc_info=True)

        # Daily target achievement digest (configurable in admin portal)
        try:
            from routes.reports import _maybe_send_target_digest
            await _maybe_send_target_digest()
        except Exception as td_e:
            logger.error(f"Target digest error: {td_e}", exc_info=True)

        # Weekly discount leaderboard digest (top discounters with MoM delta)
        try:
            from routes.reports import _maybe_send_discount_digest
            await _maybe_send_discount_digest()
        except Exception as dd_e:
            logger.error(f"Discount digest error: {dd_e}", exc_info=True)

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


# ============ SIGN-OFF (public) ============

from fastapi import Request
from fastapi.responses import HTMLResponse


class SignoffSubmit(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: Optional[str] = None
    notes: Optional[str] = None


def _signoff_page(record: dict, message: Optional[str] = None, is_success: bool = False) -> str:
    """Render a simple sign-off HTML page."""
    already = record.get("status") == "signed"
    label = record.get("label", "")
    ref = record.get("audit_ref", "")
    roles = ", ".join(r.upper() for r in record.get("roles", []))
    emp_count = record.get("employee_count", 0)
    gen_at = record.get("generated_at", "")[:19].replace("T", " ")

    banner = ""
    if message:
        color = "#10B981" if is_success else "#EF4444"
        banner = f'<div style="padding:14px 18px;border-radius:8px;background:{color}15;border:1.5px solid {color};color:{color};font-weight:600;margin-bottom:20px">{message}</div>'

    if already:
        signed_by = record.get("signed_by_name") or "—"
        signed_email = record.get("signed_by_email") or ""
        signed_at = record.get("signed_at", "")[:19].replace("T", " ")
        notes = record.get("notes") or ""
        form_section = f'''
        <div style="padding:20px;background:#F0FDF4;border:1.5px solid #10B981;border-radius:10px;margin-top:20px">
          <div style="font-weight:800;color:#065F46;font-size:14px;margin-bottom:10px">&#10004; SIGNED OFF</div>
          <table style="border-collapse:collapse;font-size:13px;color:#1F2937">
            <tr><td style="padding:4px 12px 4px 0;color:#6B7280">Signed by</td><td style="padding:4px 0"><b>{signed_by}</b> {f"&lt;{signed_email}&gt;" if signed_email else ""}</td></tr>
            <tr><td style="padding:4px 12px 4px 0;color:#6B7280">Signed at</td><td style="padding:4px 0"><b>{signed_at} UTC</b></td></tr>
            {('<tr><td style="padding:4px 12px 4px 0;color:#6B7280;vertical-align:top">Notes</td><td style="padding:4px 0;color:#374151">' + notes + '</td></tr>') if notes else ''}
          </table>
          <p style="color:#6B7280;font-size:12px;margin-top:12px;margin-bottom:0">This sign-off is timestamped and recorded in the audit trail. No further action needed.</p>
        </div>'''
    else:
        form_section = f'''
        <form method="POST" action="" style="padding:22px;background:#F9FAFB;border:1.5px solid #E5E7EB;border-radius:10px;margin-top:20px" onsubmit="this.querySelector('button').disabled=true;this.querySelector('button').innerText='Submitting...';">
          <div style="margin-bottom:14px">
            <label style="display:block;font-weight:600;color:#374151;font-size:12px;margin-bottom:5px">Reviewer Name <span style="color:#EF4444">*</span></label>
            <input name="name" required minlength="2" maxlength="120" placeholder="e.g. Jiji Sajitha" style="width:100%;box-sizing:border-box;padding:10px 12px;border:1.5px solid #D1D5DB;border-radius:6px;font-size:14px;outline:none">
          </div>
          <div style="margin-bottom:14px">
            <label style="display:block;font-weight:600;color:#374151;font-size:12px;margin-bottom:5px">Email (optional)</label>
            <input name="email" type="email" placeholder="you@nishkajewellery.com" style="width:100%;box-sizing:border-box;padding:10px 12px;border:1.5px solid #D1D5DB;border-radius:6px;font-size:14px;outline:none">
          </div>
          <div style="margin-bottom:18px">
            <label style="display:block;font-weight:600;color:#374151;font-size:12px;margin-bottom:5px">Notes (optional)</label>
            <textarea name="notes" rows="3" placeholder="Any concerns or observations..." style="width:100%;box-sizing:border-box;padding:10px 12px;border:1.5px solid #D1D5DB;border-radius:6px;font-size:14px;outline:none;font-family:inherit;resize:vertical"></textarea>
          </div>
          <label style="display:flex;align-items:flex-start;gap:8px;padding:10px 12px;background:#FDF2F4;border:1px solid #FCE7EB;border-radius:6px;margin-bottom:16px;cursor:pointer">
            <input type="checkbox" required style="margin-top:2px"> <span style="font-size:12px;color:#374151;line-height:1.4">I confirm I have reviewed the attached permission audit PDF and accept the current access matrix. I understand this sign-off is timestamped and retained for compliance records.</span>
          </label>
          <button type="submit" style="background:#C04365;color:#fff;border:none;padding:12px 24px;border-radius:6px;font-size:14px;font-weight:700;cursor:pointer">Confirm Sign-Off</button>
        </form>'''

    return f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Permission Audit Sign-Off — {ref}</title>
<style>body{{margin:0;font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#FDF2F4;min-height:100vh}}
.wrap{{max-width:620px;margin:40px auto;background:#fff;border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,0.08);overflow:hidden}}
.hdr{{background:linear-gradient(135deg,#C04365 0%,#8B2A45 100%);color:#fff;padding:22px 26px}}
.hdr h1{{margin:0;font-size:20px}}.hdr .sub{{font-size:12px;opacity:0.9;margin-top:4px}}
.body{{padding:26px}}
.meta{{background:#F9FAFB;border-radius:8px;padding:14px 18px;margin-bottom:18px}}
.meta table{{border-collapse:collapse;font-size:13px;color:#374151}}
.meta td{{padding:3px 14px 3px 0}}.meta td:first-child{{color:#6B7280;font-weight:500}}
.foot{{text-align:center;padding:14px;font-size:11px;color:#9CA3AF;background:#FAFAFA;border-top:1px solid #F0F0F0}}
</style></head><body><div class="wrap">
<div class="hdr"><h1>Permission Audit — Compliance Sign-Off</h1><div class="sub">Nishka Jewellery • Audit ref <b>{ref}</b></div></div>
<div class="body">
  {banner}
  <div class="meta"><table>
    <tr><td>Audit period</td><td><b>{label}</b></td></tr>
    <tr><td>Roles audited</td><td><b>{roles}</b></td></tr>
    <tr><td>Employees</td><td><b>{emp_count}</b></td></tr>
    <tr><td>Generated</td><td>{gen_at} UTC</td></tr>
  </table></div>
  <p style="color:#374151;font-size:13px;line-height:1.6">Review the attached PDF audit report before signing off. Your confirmation is timestamped and retained for compliance records (ISO 27001 / SOC 2 style audit trail).</p>
  {form_section}
</div>
<div class="foot">Powered by Nishka One • Bearer token: {record.get("token","")[:8]}…</div>
</div></body></html>'''


@router.get("/signoff/{token}", response_class=HTMLResponse, include_in_schema=False)
async def signoff_page(token: str):
    rec = await db.audit_signoffs.find_one({"token": token}, {"_id": 0})
    if not rec:
        return HTMLResponse('<html><body style="font-family:sans-serif;padding:40px;text-align:center"><h2>Invalid sign-off link</h2><p>This audit token does not exist or has expired.</p></body></html>', status_code=404)
    return HTMLResponse(_signoff_page(rec))


@router.post("/signoff/{token}", response_class=HTMLResponse, include_in_schema=False)
async def signoff_submit(token: str, request: Request):
    rec = await db.audit_signoffs.find_one({"token": token}, {"_id": 0})
    if not rec:
        return HTMLResponse('<html><body style="font-family:sans-serif;padding:40px;text-align:center"><h2>Invalid sign-off link</h2></body></html>', status_code=404)
    if rec.get("status") == "signed":
        return HTMLResponse(_signoff_page(rec, "This audit has already been signed off.", False))

    form = await request.form()
    name = (form.get("name") or "").strip()
    email = (form.get("email") or "").strip() or None
    notes = (form.get("notes") or "").strip() or None
    if len(name) < 2:
        return HTMLResponse(_signoff_page(rec, "Please enter a reviewer name (at least 2 characters).", False))

    client_host = request.client.host if request.client else None
    forwarded = request.headers.get("x-forwarded-for")
    ip = (forwarded.split(",")[0].strip() if forwarded else client_host) or "unknown"

    await db.audit_signoffs.update_one(
        {"token": token},
        {"$set": {
            "status": "signed",
            "signed_by_name": name,
            "signed_by_email": email,
            "notes": notes,
            "signed_at": datetime.now(timezone.utc).isoformat(),
            "signed_from_ip": ip,
            "signed_user_agent": request.headers.get("user-agent", ""),
        }},
    )
    logger.info(f"Audit signoff recorded: ref={rec.get('audit_ref')} by={name} ip={ip}")

    updated = await db.audit_signoffs.find_one({"token": token}, {"_id": 0})
    return HTMLResponse(_signoff_page(updated, "Sign-off recorded successfully. Thank you.", True))


@router.get("/reminder-settings")
async def get_reminder_settings():
    """Return current auto-reminder settings."""
    return await _get_reminder_settings()


@router.put("/reminder-settings")
async def update_reminder_settings(settings: AutoReminderSettings):
    """Enable/disable auto-reminders and set the day markers (e.g. [3, 7])."""
    days = sorted(set(d for d in settings.reminder_days if d > 0))
    await db.app_settings.update_one(
        {"key": SETTINGS_KEY},
        {"$set": {"key": SETTINGS_KEY, "enabled": settings.enabled, "reminder_days": days,
                  "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )
    return {"enabled": settings.enabled, "reminder_days": days}


@router.post("/reminder-settings/test")
async def test_auto_reminders():
    """Manually trigger the auto-reminder scan (useful for testing)."""
    await _check_and_send_auto_reminders()
    return {"message": "Auto-reminder scan completed. Check /signoffs for updates."}


@router.get("/escalation-settings")
async def get_escalation_settings_api():
    """Return current escalation settings."""
    return await _get_escalation_settings()


@router.put("/escalation-settings")
async def update_escalation_settings(settings: EscalationSettings):
    """Enable/disable escalation, set day threshold, default escalator, and per-role overrides."""
    day = max(1, int(settings.escalation_day or 14))
    overrides = {k.lower(): v for k, v in (settings.role_overrides or {}).items() if k and v}
    await db.app_settings.update_one(
        {"key": ESCALATION_KEY},
        {"$set": {
            "key": ESCALATION_KEY,
            "enabled": settings.enabled,
            "escalation_day": day,
            "default_escalator_employee_id": settings.default_escalator_employee_id or None,
            "role_overrides": overrides,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    return await _get_escalation_settings()


@router.post("/escalation-settings/test")
async def test_escalation():
    """Manually trigger the escalation scan."""
    await _check_and_send_escalations()
    return {"message": "Escalation scan completed. Check /signoffs for updates."}


@router.get("/review-trigger-settings")
async def get_review_trigger_settings_api():
    return await _get_review_trigger_settings()


@router.put("/review-trigger-settings")
async def update_review_trigger_settings(settings: ReviewTriggerSettings):
    await db.app_settings.update_one(
        {"key": REVIEW_TRIGGERS_KEY},
        {"$set": {
            "key": REVIEW_TRIGGERS_KEY,
            "enabled": settings.enabled,
            "threshold": max(1, int(settings.threshold or 3)),
            "window_months": max(1, int(settings.window_months or 6)),
            "notify_employee_ids": settings.notify_employee_ids or [],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    return await _get_review_trigger_settings()


@router.post("/review-trigger-settings/test")
async def test_review_triggers():
    """Manually run the review-trigger scan."""
    await _check_and_fire_review_triggers()
    return {"message": "Review-trigger scan completed."}


@router.get("/review-triggers")
async def list_review_triggers(limit: int = 100):
    """List all historical review triggers."""
    out = []
    async for r in db.audit_review_triggers_fired.find({}, {"_id": 0}).sort("fired_at", -1).limit(limit):
        out.append(r)
    return {"triggers": out}


@router.get("/churn-heatmap")
async def churn_heatmap(months: int = 6):
    """Analyze permission churn across recent audits.

    Returns a matrix {role -> {module -> change_count}} aggregated over audits
    in the given window. Change = any action added/removed for any employee of
    that role in that module between consecutive audits.
    """
    from datetime import timedelta
    since = (datetime.now(timezone.utc) - timedelta(days=months * 31)).isoformat()
    audits = []
    async for a in db.audit_signoffs.find(
        {"generated_at": {"$gte": since}, "permissions_snapshot": {"$exists": True, "$ne": []}},
        {"_id": 0, "audit_ref": 1, "generated_at": 1, "permissions_snapshot": 1, "roles": 1},
    ).sort("generated_at", 1):
        audits.append(a)

    if len(audits) < 2:
        return {"months": months, "audit_count": len(audits), "roles": [], "modules": [], "matrix": {}, "top_volatile": [], "note": "Need at least 2 audits for churn analysis."}

    # Build per-audit {employee_id -> {role, effective}}
    snaps = []
    for a in audits:
        m = {e["employee_id"]: {"role": (e.get("role") or "").lower(), "effective": e.get("effective") or {}} for e in a["permissions_snapshot"]}
        snaps.append(m)

    # Walk consecutive pairs, count changes per (role, module)
    churn = {}  # {role: {module: count}}
    for i in range(1, len(snaps)):
        prev_map, cur_map = snaps[i - 1], snaps[i]
        common_ids = set(prev_map.keys()) & set(cur_map.keys())
        for eid in common_ids:
            cur = cur_map[eid]; prev = prev_map[eid]
            role = cur["role"] or prev["role"] or "employee"
            cur_eff, prev_eff = cur["effective"], prev["effective"]
            all_mods = set(cur_eff.keys()) | set(prev_eff.keys())
            for mod in all_mods:
                if set(cur_eff.get(mod) or []) != set(prev_eff.get(mod) or []):
                    churn.setdefault(role, {}).setdefault(mod, 0)
                    churn[role][mod] += 1

    # Flatten top 5 volatile cells
    volatile = []
    for role, mods in churn.items():
        for mod, cnt in mods.items():
            volatile.append({"role": role, "module": mod, "changes": cnt})
    volatile.sort(key=lambda x: x["changes"], reverse=True)

    # Collect unique roles & modules for the UI grid
    roles_out = sorted(churn.keys())
    modules_out = sorted({m for mods in churn.values() for m in mods.keys()})

    return {
        "months": months,
        "audit_count": len(audits),
        "window_start": audits[0]["generated_at"],
        "window_end": audits[-1]["generated_at"],
        "roles": roles_out,
        "modules": modules_out,
        "matrix": churn,
        "top_volatile": volatile[:10],
    }


@router.get("/signoff/{token}/diff")
async def audit_diff(token: str):
    """Diff this audit's permissions_snapshot vs the previous audit with the same roles set.

    Returns:
      - added_employees: in current, not in previous
      - removed_employees: in previous, not in current
      - changed_employees: same employee, diff in any module's actions
      - unchanged_count: per-employee with identical snapshots
    """
    current = await db.audit_signoffs.find_one({"token": token}, {"_id": 0})
    if not current:
        raise HTTPException(404, detail="Audit not found")
    if not current.get("permissions_snapshot"):
        raise HTTPException(400, detail="This audit has no permissions_snapshot (legacy pre-archive audit)")

    # Find previous audit with same roles (sorted by generated_at desc)
    prev = await db.audit_signoffs.find_one(
        {
            "token": {"$ne": token},
            "roles": current.get("roles"),
            "generated_at": {"$lt": current.get("generated_at")},
            "permissions_snapshot": {"$exists": True, "$ne": []},
        },
        {"_id": 0},
        sort=[("generated_at", -1)],
    )
    if not prev:
        return {
            "current_ref": current.get("audit_ref"),
            "previous_ref": None,
            "message": "No prior audit with matching roles found — this is the first snapshot.",
            "added_employees": [],
            "removed_employees": [],
            "changed_employees": [],
            "unchanged_count": 0,
        }

    cur_map = {e["employee_id"]: e for e in current["permissions_snapshot"]}
    prev_map = {e["employee_id"]: e for e in prev["permissions_snapshot"]}

    cur_ids = set(cur_map.keys())
    prev_ids = set(prev_map.keys())

    added = [cur_map[eid] for eid in sorted(cur_ids - prev_ids)]
    removed = [prev_map[eid] for eid in sorted(prev_ids - cur_ids)]

    changed = []
    unchanged = 0
    for eid in sorted(cur_ids & prev_ids):
        cur_eff = cur_map[eid].get("effective", {})
        prev_eff = prev_map[eid].get("effective", {})
        all_mods = set(cur_eff.keys()) | set(prev_eff.keys())
        gained_mods, lost_mods, tweaked_mods = [], [], []
        for mod in sorted(all_mods):
            cur_acts = set(cur_eff.get(mod) or [])
            prev_acts = set(prev_eff.get(mod) or [])
            if cur_acts == prev_acts:
                continue
            gained = sorted(cur_acts - prev_acts)
            lost = sorted(prev_acts - cur_acts)
            if cur_acts and not prev_acts:
                gained_mods.append({"module": mod, "actions": gained})
            elif prev_acts and not cur_acts:
                lost_mods.append({"module": mod, "actions": lost})
            else:
                tweaked_mods.append({"module": mod, "gained": gained, "lost": lost})
        if gained_mods or lost_mods or tweaked_mods:
            emp = cur_map[eid]
            prev_role = prev_map[eid].get("role")
            cur_role = emp.get("role")
            changed.append({
                "employee_id": eid,
                "name": emp.get("name"),
                "role": cur_role,
                "role_changed": cur_role != prev_role,
                "previous_role": prev_role if cur_role != prev_role else None,
                "gained_modules": gained_mods,
                "lost_modules": lost_mods,
                "tweaked_modules": tweaked_mods,
            })
        else:
            unchanged += 1

    return {
        "current_ref": current.get("audit_ref"),
        "current_generated_at": current.get("generated_at"),
        "previous_ref": prev.get("audit_ref"),
        "previous_generated_at": prev.get("generated_at"),
        "added_employees": added,
        "removed_employees": removed,
        "changed_employees": changed,
        "unchanged_count": unchanged,
    }


@router.get("/signoff/{token}/pdf", include_in_schema=False)
async def download_signoff_pdf(token: str):
    """Download the archived audit PDF from object storage."""
    from fastapi.responses import Response as FAResponse
    rec = await db.audit_signoffs.find_one({"token": token}, {"_id": 0})
    if not rec:
        raise HTTPException(404, detail="Audit not found")
    storage_path = rec.get("storage_path")
    if not storage_path:
        # Not archived — regenerate on the fly
        job = await db[COL].find_one({"id": rec.get("job_id")}, {"_id": 0}) if rec.get("job_id") else None
        if not job:
            raise HTTPException(404, detail="Audit PDF not available (not archived and source job missing)")
        users = []
        async for u in db.users.find({"role": {"$in": job.get("roles") or []}}, {"_id": 0}).sort("name", 1):
            users.append(u)
        users_data = []
        for u in users:
            eff = await _compute_effective_for(u)
            users_data.append({"employee_id": u.get("employee_id"), "name": u.get("name"),
                               "role": (u.get("role") or "employee").lower(), "designation": u.get("designation"), **eff})
        public_base = os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or ""
        pdf_bytes = await asyncio.to_thread(_build_pdf, users_data, job.get("roles") or [], rec.get("label", ""),
                                             f"{public_base}/api/permission-audits/signoff/{token}", rec.get("audit_ref", ""))
    else:
        from helpers.object_storage import get_object
        got = await asyncio.to_thread(get_object, storage_path)
        if not got:
            raise HTTPException(500, detail="Failed to retrieve archived PDF")
        pdf_bytes, _ = got
    filename = f"{rec.get('audit_ref', 'audit')}.pdf"
    return FAResponse(content=pdf_bytes, media_type="application/pdf",
                      headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/signoffs")
async def list_signoffs(limit: int = 100):
    """Admin-facing list of all audit sign-off records."""
    out = []
    async for r in db.audit_signoffs.find({}, {"_id": 0}).sort("generated_at", -1).limit(limit):
        out.append(r)
    return {"signoffs": out}


@router.post("/signoff/{token}/remind")
async def signoff_remind(token: str):
    """Send a reminder email to the audit recipients for a pending sign-off."""
    rec = await db.audit_signoffs.find_one({"token": token}, {"_id": 0})
    if not rec:
        raise HTTPException(404, detail="Sign-off record not found")
    if rec.get("status") == "signed":
        return {"success": False, "error": "Audit is already signed off."}

    to_emails = rec.get("recipients") or []
    if not to_emails:
        return {"success": False, "error": "No recipients recorded for this audit."}

    public_base = os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or ""
    signoff_url = f"{public_base}/api/permission-audits/signoff/{token}"
    audit_ref = rec.get("audit_ref", "")
    label = rec.get("label", "")
    uae_now = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%d/%m/%Y %H:%M")

    # Compute days since generation
    try:
        gen = datetime.fromisoformat(rec["generated_at"].replace("Z","+00:00"))
        age_days = (datetime.now(timezone.utc) - gen).days
    except Exception:
        age_days = 0

    subject = f"[REMINDER] Permission audit sign-off still pending — {audit_ref}"
    html_body = f"""
    <div style="font-family:Arial,Helvetica,sans-serif;color:#111827">
      <p><b style="color:#EF4444">Friendly reminder:</b> the permission audit <b>{audit_ref}</b> ({label}) is still awaiting your compliance sign-off — generated <b>{age_days} day{'s' if age_days != 1 else ''} ago</b>.</p>
      <table style="border-collapse:collapse;margin:10px 0">
        <tr><td style="padding:4px 10px;color:#6B7280">Audit Ref</td><td style="padding:4px 10px"><b>{audit_ref}</b></td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Roles audited</td><td style="padding:4px 10px">{', '.join(r.upper() for r in rec.get('roles', []))}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Employees</td><td style="padding:4px 10px">{rec.get('employee_count', 0)}</td></tr>
        <tr><td style="padding:4px 10px;color:#6B7280">Reminder sent</td><td style="padding:4px 10px">{uae_now} UAE</td></tr>
      </table>
      <p style="margin:18px 0 8px">Please click the button below to review the audit and record your sign-off:</p>
      <p style="margin:0 0 18px"><a href="{signoff_url}" style="display:inline-block;background:#C04365;color:#fff;text-decoration:none;padding:12px 22px;border-radius:6px;font-weight:700;font-size:14px">Review &amp; Sign Off</a></p>
      <p style="color:#6B7280;font-size:11px">Link: <span style="color:#C04365;word-break:break-all">{signoff_url}</span></p>
      <p style="color:#6B7280;font-size:12px;margin-top:18px">This is an automated compliance reminder from Nishka One.</p>
    </div>
    """
    from routes.scheduled_reports import _send_email
    result = await _send_email(to_emails, subject, html_body)
    if result.get("success"):
        await db.audit_signoffs.update_one(
            {"token": token},
            {"$inc": {"reminder_count": 1}, "$set": {"last_reminder_at": datetime.now(timezone.utc).isoformat()}},
        )
    result["recipients"] = to_emails
    return result



# ============ MASS REVOKE (auto-review triggers enforcement) ============

@router.get("/mass-revoke/candidates")
async def mass_revoke_candidates(role: str, module: str):
    """List users with the given role that currently have any permission in the module.

    Returns per-user effective permissions, override flag and the source
    (role_default vs override), so the admin can review before revoking.
    """
    role_l = (role or "").lower()
    if not role_l or not module:
        raise HTTPException(400, detail="role and module are required")

    users: List[dict] = []
    async for u in db.users.find({"role": role_l}, {"_id": 0}).sort("name", 1):
        users.append(u)

    out = []
    for u in users:
        eff = await _compute_effective_for(u)
        effective_acts = list(eff["effective_permissions"].get(module) or [])
        if not effective_acts:
            continue
        override_acts = list(eff["override_permissions"].get(module) or []) if module in eff["override_permissions"] else None
        role_acts = list(eff["role_defaults"].get(module) or [])
        source = "override" if override_acts is not None else "role_default"
        out.append({
            "employee_id": u.get("employee_id"),
            "name": u.get("name"),
            "role": role_l,
            "designation": u.get("designation"),
            "department": u.get("department"),
            "effective_actions": effective_acts,
            "override_actions": override_acts,
            "role_default_actions": role_acts,
            "source": source,
        })
    return {
        "role": role_l,
        "module": module,
        "count": len(out),
        "users": out,
    }


@router.post("/mass-revoke")
async def mass_revoke(req: MassRevokeRequest):
    """Revoke a module's access for a list of users (role × module) and fire a fresh audit.

    For each targeted user we write an explicit `user_rbac_overrides` entry that
    sets the module's permission list to `[]`. This guarantees the revocation
    persists even if the role default would otherwise grant access. A mass
    revoke action is also logged to `mass_revoke_actions` for the audit trail.
    """
    role_l = (req.role or "").lower()
    module = req.module
    eids = [e for e in (req.employee_ids or []) if e]
    if not role_l or not module or not eids:
        raise HTTPException(400, detail="role, module and at least one employee_id are required")

    affected: List[dict] = []
    skipped: List[dict] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for eid in eids:
        user = await db.users.find_one({"employee_id": eid}, {"_id": 0})
        if not user:
            skipped.append({"employee_id": eid, "reason": "user not found"})
            continue
        if (user.get("role") or "").lower() != role_l:
            skipped.append({"employee_id": eid, "reason": f"role mismatch (is {user.get('role')})"})
            continue
        if (user.get("role") or "").lower() == "superadmin":
            skipped.append({"employee_id": eid, "reason": "superadmin cannot be revoked"})
            continue

        existing = await db.user_rbac_overrides.find_one({"employee_id": eid}, {"_id": 0}) or {}
        existing_perms = dict(existing.get("permissions") or {})
        previous_actions = list(existing_perms.get(module) or [])
        # Explicit empty list blocks access even if role default grants it
        existing_perms[module] = []

        await db.user_rbac_overrides.update_one(
            {"employee_id": eid},
            {"$set": {
                "employee_id": eid,
                "permissions": existing_perms,
                "updated_by": req.actor_employee_id or "mass_revoke",
                "updated_at": now_iso,
                "last_mass_revoke_at": now_iso,
                "last_mass_revoke_module": module,
            }},
            upsert=True,
        )

        # Sync module visibility matrix as well (best-effort)
        rbac_to_mod = {
            "forms": "forms", "employees": "hr_team", "attendance": "attendance",
            "sales_dashboard": "sales", "incentives": "incentives", "sop": "sop",
            "helpdesk": "tickets", "appraisals": "appraisals", "task_management": "tasks",
            "branches": "branches", "crm": "crm", "walk_ins": "walk_ins",
        }
        if module in rbac_to_mod:
            mod_key = rbac_to_mod[module]
            em = await db.employee_module_overrides.find_one({"employee_id": eid})
            current_mods = (em or {}).get("modules", {}) or {}
            current_mods[mod_key] = False
            await db.employee_module_overrides.update_one(
                {"employee_id": eid},
                {"$set": {
                    "employee_id": eid,
                    "modules": current_mods,
                    "updated_by": req.actor_employee_id or "mass_revoke",
                    "updated_at": now_iso,
                }},
                upsert=True,
            )

        affected.append({
            "employee_id": eid,
            "name": user.get("name"),
            "previous_actions": previous_actions,
        })

    # Record the mass revoke action for the audit trail
    action_id = str(uuid.uuid4())
    await db.mass_revoke_actions.insert_one({
        "id": action_id,
        "role": role_l,
        "module": module,
        "reason": req.reason,
        "actor_employee_id": req.actor_employee_id or "mass_revoke",
        "affected_employees": affected,
        "skipped_employees": skipped,
        "affected_count": len(affected),
        "created_at": now_iso,
    })

    # Fire a fresh consolidated audit for the role so the new state is archived.
    audit_ref: Optional[str] = None
    try:
        if affected:
            audit_ref = await _run_mass_revoke_audit(role_l, module, action_id)
    except Exception as e:
        logger.error("Mass revoke audit generation failed: %s", e)

    # Notify compliance reviewers via in-app notifications
    try:
        review_settings = await _get_review_trigger_settings()
        notify_ids = set(review_settings.get("notify_employee_ids") or [])
        # Always include admin/HR actors for visibility
        async for u in db.users.find({"role": {"$in": ["superadmin", "hr", "coo"]}}, {"_id": 0, "employee_id": 1}):
            notify_ids.add(u.get("employee_id"))
        notify_ids.discard(None)
        for nid in notify_ids:
            await db.notifications.insert_one({
                "id": str(uuid.uuid4()),
                "employee_id": nid,
                "type": "mass_revoke",
                "title": f"Mass Revoke Applied: {role_l.upper()} × {module}",
                "message": f"{len(affected)} user(s) had '{module}' access stripped. Audit ref: {audit_ref or 'n/a'}.",
                "priority": "high",
                "read": False,
                "created_at": now_iso,
                "meta": {"action_id": action_id, "role": role_l, "module": module, "affected_count": len(affected)},
            })
    except Exception as e:
        logger.error("Mass revoke notifications failed: %s", e)

    return {
        "action_id": action_id,
        "role": role_l,
        "module": module,
        "affected_count": len(affected),
        "affected_employees": affected,
        "skipped_employees": skipped,
        "audit_ref": audit_ref,
    }


async def _run_mass_revoke_audit(role: str, module: str, action_id: str) -> str:
    """Generate a consolidated audit PDF for the role immediately after a mass revoke."""
    users = []
    async for u in db.users.find({"role": role}, {"_id": 0}).sort("name", 1):
        users.append(u)
    users_data = []
    for u in users:
        eff = await _compute_effective_for(u)
        users_data.append({
            "employee_id": u.get("employee_id"),
            "name": u.get("name"),
            "role": (u.get("role") or "employee").lower(),
            "designation": u.get("designation"),
            **eff,
        })

    label = f"Mass Revoke • {role.upper()} × {module}"
    audit_ref = datetime.now(timezone.utc).strftime("MR-%Y%m%d-%H%M%S")
    public_base = os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or ""
    token = uuid.uuid4().hex[:16]
    signoff_url = f"{public_base}/api/permission-audits/signoff/{token}" if public_base else None
    pdf_bytes = await asyncio.to_thread(_build_pdf, users_data, [role], label, signoff_url, audit_ref)

    # Archive to object storage (best-effort)
    storage_path = None
    try:
        from helpers.object_storage import put_object
        ym = (datetime.now(timezone.utc) + UAE_OFFSET).strftime("%Y/%m")
        path = f"nishka-one/audits/mass-revoke/{ym}/{audit_ref}.pdf"
        result = await asyncio.to_thread(put_object, path, pdf_bytes, "application/pdf")
        if result and result.get("path"):
            storage_path = result["path"]
    except Exception as e:
        logger.warning("Mass revoke PDF archive failed: %s", e)

    snapshot = [{
        "employee_id": u["employee_id"], "name": u["name"], "role": u["role"],
        "effective": u.get("effective_permissions") or {},
        "override": u.get("override_permissions") or {},
        "has_override": u.get("has_override", False),
    } for u in users_data]

    await db.audit_signoffs.insert_one({
        "token": token,
        "audit_ref": audit_ref,
        "label": label,
        "roles": [role],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "storage_path": storage_path,
        "permissions_snapshot": snapshot,
        "status": "signed",
        "signed_at": datetime.now(timezone.utc).isoformat(),
        "signed_by": "mass_revoke_auto",
        "source": "mass_revoke",
        "mass_revoke_action_id": action_id,
        "mass_revoke_module": module,
    })
    return audit_ref


@router.get("/mass-revoke/history")
async def mass_revoke_history(limit: int = 50):
    """Recent mass revoke actions, most recent first."""
    out = []
    async for r in db.mass_revoke_actions.find({}, {"_id": 0}).sort("created_at", -1).limit(limit):
        out.append(r)
    return {"actions": out, "count": len(out)}
