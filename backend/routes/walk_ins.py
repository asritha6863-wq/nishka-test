"""
Walk-In Analytics Module
Tracks retail store foot traffic with hourly granularity + real-time live counter.
Supports daily/weekly/monthly/yearly analysis and branch comparison.
"""
from fastapi import APIRouter, HTTPException, Query, Depends, Request
from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from datetime import datetime, timezone, timedelta
from database import db
from bson import ObjectId
from helpers.date_format import fmt_range
from helpers.branch_scope import normalize_branch
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor
from helpers.walkin_access import walkin_disabled_for, WALKIN_HO_NAMES
import math
import os
import logging

logger = logging.getLogger(__name__)

HO_BLOCKED_MSG = "Walk-In Tracker is not available for Head Office staff"


async def _block_ho_staff(request: Request):
    eid = str(current_actor(request).get("employee_id") or "")
    if eid and await walkin_disabled_for(eid):
        raise HTTPException(status_code=403, detail=HO_BLOCKED_MSG)


async def _check_entry_scope(employee_id: str, branch: Optional[str]):
    """pt.312 — store directors / zonal directors may log entries like managers (user choice, replaces the
    pt.287 analytics-only rule), but every branch-restricted role is limited to the store(s) they lead."""
    role, allowed = await get_user_branches(str(employee_id))
    if role is None:
        raise HTTPException(404, "User not found")
    if allowed is None or is_full_access(str(employee_id), role):
        return
    if branch and normalize_branch(branch) not in {normalize_branch(b) for b in allowed}:
        raise HTTPException(status_code=403, detail=f"You can only log walk-ins for your own store(s): {', '.join(sorted(allowed))}")


router = APIRouter(prefix="/api/walk-ins", tags=["Walk-Ins"], dependencies=[Depends(_block_ho_staff)])

# ── Models ──────────────────────────────────────────────

class WalkInEntry(BaseModel):
    branch: str
    date: str  # YYYY-MM-DD
    hour_slot: int = Field(ge=0, le=23)
    walk_in_count: int = Field(ge=0)
    conversion_count: int = Field(ge=0, default=0)

class BulkWalkInEntry(BaseModel):
    branch: str
    date: str  # YYYY-MM-DD
    entries: List[dict]  # [{hour_slot, walk_in_count, conversion_count}]
    force: bool = False  # pt.315 — overwrite hours that already carry live keypad counts

class LiveWalkInEntry(BaseModel):
    employee_id: str
    branch: Optional[str] = None  # auto from profile if not provided
    group_size: int = Field(ge=1, le=99)
    category: str  # "purchase" or "scheme"
    attended_by: Optional[str] = None  # pt.107 — employee_id of the staff who attended this group

class WalkInTarget(BaseModel):
    branch: str
    daily_target: int = Field(ge=1, le=9999)  # groups per day

# ── Rush Hour Alert Settings ───────────────────────────

# Default tiered thresholds (configurable via API)
DEFAULT_RUSH_SETTINGS = {
    "tiers": [
        {"level": 1, "groups": 3, "window_minutes": 10, "notify_roles": ["manager", "director"], "cooldown_minutes": 30, "label": "Rush Detected", "enabled": True},
        {"level": 2, "groups": 5, "window_minutes": 15, "notify_roles": ["coo"], "cooldown_minutes": 30, "label": "High Rush", "enabled": True},
        {"level": 3, "groups": 10, "window_minutes": 15, "notify_roles": ["chairman"], "cooldown_minutes": 60, "label": "Critical Rush", "enabled": True},
    ]
}

DEFAULT_ESCALATION_SETTINGS = {
    "rush_tiers": DEFAULT_RUSH_SETTINGS["tiers"],
    "auto_escalation": {
        "enabled": True,
        "persist_minutes": 15,  # If rush persists for this long, escalate to next tier
    },
    "unattended_sla": {
        "enabled": True,
        "threshold_minutes": 5,  # If groups enter but no purchase/scheme within X min
        "notify_roles": ["manager"],
        "cooldown_minutes": 15,
    },
    "editable_by_roles": ["superadmin", "coo"],
}


async def get_escalation_settings():
    """Get full escalation settings from DB or return defaults."""
    settings = await db.escalation_settings.find_one({}, {"_id": 0})
    if settings:
        return settings
    # Migrate from old rush_alert_settings if exists
    old = await db.rush_alert_settings.find_one({}, {"_id": 0})
    if old and "tiers" in old:
        merged = {**DEFAULT_ESCALATION_SETTINGS, "rush_tiers": old["tiers"]}
        return merged
    return DEFAULT_ESCALATION_SETTINGS

async def get_rush_settings():
    """Get rush alert settings — pulls from escalation_settings or legacy."""
    esc = await get_escalation_settings()
    return {"tiers": esc.get("rush_tiers", DEFAULT_RUSH_SETTINGS["tiers"])}

async def get_branch_staff_count(branch: str):
    """Get count of staff currently checked in at a branch today."""
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today = now.strftime("%Y-%m-%d")
    # Get employees assigned to this branch (normalized so 'AL KARAMA' == 'KARAMA')
    canon = normalize_branch(branch)
    emp_ids = [
        u["employee_id"]
        async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "branch_id": 1})
        if normalize_branch(u.get("branch_id")) == canon
    ]
    if not emp_ids:
        return {"total_assigned": 0, "checked_in": 0, "employee_ids": []}
    # Check attendance for today
    checked_in = await db.attendance.find(
        {"employee_id": {"$in": emp_ids}, "date": today, "status": {"$ne": "not_checked_in"}},
        {"_id": 0, "employee_id": 1, "name": 1, "check_in_time": 1}
    ).to_list(500)
    return {
        "total_assigned": len(emp_ids),
        "checked_in": len(checked_in),
        "employee_ids": [c["employee_id"] for c in checked_in],
    }

async def _branch_role_recipients(branch: str, role: str) -> list:
    """pt.291 — ONLY the store's Director / Manager as set in Branch Management
    (no more users.branch_id / assigned_branches scans, so a director who also
    has other stores assigned never receives another store's alerts)."""
    from helpers.alert_routing import store_team_ids
    return sorted(await store_team_ids(branch, [role]))


async def _tier_recipients(branch: str, roles: list) -> list:
    """Rush / SLA / escalation tiers: store roles → Branch-Management team, global roles → 001 · 002 · 007."""
    from helpers.alert_routing import resolve_alert_recipients
    return sorted(await resolve_alert_recipients(branch, roles))


async def _walkin_channels_meta(esc: dict) -> list:
    """Ordered alert channels for a branch as {key, label, roles}."""
    rush_tiers = esc.get("rush_tiers", DEFAULT_RUSH_SETTINGS["tiers"])
    sla_roles = (esc.get("unattended_sla") or {}).get("notify_roles", ["manager"])
    meta = [{"key": "daily_summary", "label": "Daily Walk-In Summary",
             "roles": ["manager", "director"]}]
    for tier in rush_tiers:
        if not tier.get("enabled", True):
            continue
        meta.append({
            "key": f"rush_l{tier.get('level')}",
            "label": f"{tier.get('label', 'Rush')} (\u2265{tier.get('groups')} groups)",
            "roles": tier.get("notify_roles", []),
        })
    meta.append({"key": "unattended_sla", "label": "Unattended SLA", "roles": sla_roles})
    return meta


async def _resolve_channel_ids(canon: str, roles: list) -> set:
    """Resolve employee IDs for a set of roles — global roles → 001 · 002 · 007,
    store roles → the store's Branch-Management Director / Manager."""
    return set(await _tier_recipients(canon, roles))


async def _detail_recipients(ids: set) -> list:
    out = []
    async for u in db.users.find(
        {"employee_id": {"$in": list(ids)}},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1,
         "email": 1, "work_email": 1, "mobile_number": 1},
    ):
        out.append({
            "employee_id": u.get("employee_id"),
            "name": u.get("name") or "",
            "role": u.get("role") or "",
            "email": u.get("email") or u.get("work_email") or "",
            "whatsapp": u.get("mobile_number") or "",
        })
    return sorted(out, key=lambda x: (x["role"], x["name"]))


@router.get("/notification-routing")
async def notification_routing(branch: str = Query(..., description="Branch name (any spelling)")):
    """Preview exactly who receives each walk-in alert for a branch — so a
    mis-posting (wrong/empty recipient list) is caught before it goes out.
    Resolution mirrors the live alert paths (branch-normalized)."""
    canon = normalize_branch(branch)
    esc = await get_escalation_settings()
    tests = {}
    async for t in db.walk_in_routing_tests.find({"branch": canon}, {"_id": 0}):
        tests[t.get("channel_key")] = t.get("last_tested_at")
    channels = []
    for meta in await _walkin_channels_meta(esc):
        ids = await _resolve_channel_ids(canon, meta["roles"])
        channels.append({**meta, "recipients": await _detail_recipients(ids),
                         "last_tested_at": tests.get(meta["key"])})
    return {"branch": canon, "channels": channels}


class RoutingTestRequest(BaseModel):
    branch: str
    channel_key: str
    include_whatsapp: bool = False


@router.post("/notification-routing/test")
async def notification_routing_test(req: RoutingTestRequest):
    """Send a clearly-labelled TEST alert to a channel's resolved recipients so
    you can confirm the right people are reachable. In-app always (same path as
    real walk-in alerts); WhatsApp optionally (approved template)."""
    from helpers.notifications import create_bulk_notifications

    canon = normalize_branch(req.branch)
    esc = await get_escalation_settings()
    meta = next((m for m in await _walkin_channels_meta(esc) if m["key"] == req.channel_key), None)
    if not meta:
        raise HTTPException(404, f"Unknown channel '{req.channel_key}'")

    recipients = await _detail_recipients(await _resolve_channel_ids(canon, meta["roles"]))
    if not recipients:
        return {"channel": meta["label"], "branch": canon, "recipient_count": 0,
                "in_app_sent": 0, "whatsapp_sent": 0, "whatsapp_failed": 0,
                "note": "No recipients configured — nobody would receive this alert."}

    emp_ids = [r["employee_id"] for r in recipients]
    in_app_sent = await create_bulk_notifications(
        employee_ids=emp_ids,
        title=f"\U0001F514 TEST — Walk-in routing check ({canon})",
        message=(f"This is a TEST of the '{meta['label']}' alert for {canon}. "
                 f"You received it because you're configured as a recipient. No action needed."),
        notification_type="routing_test",
        reference_type="walk_in_routing_test",
        reference_id=f"{canon}_{req.channel_key}",
    )

    whatsapp_sent = 0
    whatsapp_failed = 0
    if req.include_whatsapp:
        from routes.whatsapp_service import send_whatsapp_text
        text = (f"\U0001F514 Nishka TEST alert — '{meta['label']}' routing for {canon}. "
                f"You're set up to receive these walk-in alerts. No action needed.")
        for r in recipients:
            phone = (r.get("whatsapp") or "").strip()
            if not phone:
                whatsapp_failed += 1
                continue
            try:
                res = await send_whatsapp_text(phone, text)
                if res.get("success"):
                    whatsapp_sent += 1
                else:
                    whatsapp_failed += 1
            except Exception as e:
                logger.warning(f"Routing test WhatsApp to {phone} failed: {e}")
                whatsapp_failed += 1

    await db.walk_in_routing_tests.update_one(
        {"branch": canon, "channel_key": req.channel_key},
        {"$set": {"last_tested_at": datetime.now(timezone.utc).isoformat(),
                  "last_recipient_count": len(recipients),
                  "last_included_whatsapp": req.include_whatsapp}},
        upsert=True,
    )
    return {
        "channel": meta["label"], "branch": canon,
        "recipient_count": len(recipients),
        "in_app_sent": in_app_sent,
        "whatsapp_sent": whatsapp_sent,
        "whatsapp_failed": whatsapp_failed,
    }


async def check_rush_and_alert(branch: str, employee_name: str):
    """Check if rush thresholds are exceeded and send tiered alerts."""
    from helpers.notifications import create_notification, create_bulk_notifications
    settings = await get_rush_settings()
    now = datetime.now(timezone.utc)
    uae_now = now + timedelta(hours=4)
    today = uae_now.strftime("%Y-%m-%d")
    rush_triggered = None

    for tier in settings.get("tiers", []):
        window = timedelta(minutes=tier["window_minutes"])
        cutoff = now - window
        # Count groups in the time window for this branch
        count = await db.walk_in_live_entries.count_documents({
            "branch": branch,
            "date": today,
            "timestamp": {"$gte": cutoff.isoformat()},
        })
        if count < tier["groups"]:
            continue
        # Check cooldown
        last_alert = await db.rush_alerts.find_one(
            {"branch": branch, "level": tier["level"]},
            sort=[("created_at", -1)]
        )
        if last_alert:
            last_time = datetime.fromisoformat(last_alert["created_at"])
            if (now - last_time).total_seconds() < tier["cooldown_minutes"] * 60:
                continue
        # Get staff info
        staff = await get_branch_staff_count(branch)
        time_str = uae_now.strftime("%I:%M %p")
        msg = (
            f"{tier['label']} at {branch} — {count} groups in last {tier['window_minutes']} min! "
            f"Staff present: {staff['checked_in']}/{staff['total_assigned']}. Time: {time_str}"
        )
        # Find recipients by role for this branch (pt.291 — store team from Branch Management)
        recipients = await _tier_recipients(branch, tier["notify_roles"])
        if recipients:
            await create_bulk_notifications(
                employee_ids=list(set(recipients)),
                title=f"{tier['label']} — {branch}",
                message=msg,
                notification_type="rush_alert",
                reference_type="walk_in_rush",
                reference_id=f"{branch}_{today}_{tier['level']}"
            )
        # Log the alert
        await db.rush_alerts.insert_one({
            "branch": branch,
            "level": tier["level"],
            "label": tier["label"],
            "groups_count": count,
            "window_minutes": tier["window_minutes"],
            "staff_present": staff["checked_in"],
            "staff_total": staff["total_assigned"],
            "recipients": recipients,
            "triggered_by": employee_name,
            "created_at": now.isoformat(),
            "date": today,
        })
        rush_triggered = {"level": tier["level"], "label": tier["label"], "count": count, "staff": staff}
    return rush_triggered

# ── Helpers ─────────────────────────────────────────────

async def get_user_branches(employee_id: str):
    """Get branches the user is allowed to see based on role."""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "branch_id": 1, "assigned_branches": 1}
    )
    if not user:
        return None, None
    role = user.get("role", "")
    HO = ["HEAD OFFICE", "HO"]
    branch_id = normalize_branch(user.get("branch_id"))   # pt.579 — staff saved as 'QUOZ' / 'AL QUOZ' are the same store
    assigned = user.get("assigned_branches") or []
    # Operational roles see all
    if role in ["superadmin", "hr", "coo", "md", "chairman"] or branch_id in HO:
        return role, None  # None = all branches
    # v213.136 — A user also sees any RETAIL store they are assigned to manage or
    # direct in Branch Management (db.masters), even if their HR posting
    # (users.branch_id) lags behind. Keeps Walk-In visibility in sync with the
    # Branch Management screen, e.g. a manager named for KARAMA there sees
    # KARAMA's walk-ins. Head Office is never a retail store, so it is dropped.
    allowed_set = {normalize_branch(b) for b in assigned if b}
    if branch_id and branch_id not in HO:
        allowed_set.add(branch_id)
    async for m in db.masters.find(
        {"master_type": "branch",
         "$or": [{"metadata.manager_id": employee_id}, {"metadata.director_id": employee_id}]},
        {"_id": 0, "value": 1, "metadata": 1},
    ):
        bid = normalize_branch(m.get("value") or (m.get("metadata") or {}).get("branch_id"))
        if bid and bid not in HO:
            allowed_set.add(bid)
    allowed_set = {b for b in allowed_set if b and b not in HO}
    if allowed_set:
        return role, sorted(allowed_set)
    # Directors with no resolvable store fall back to all; everyone else to none.
    if role in ["director", "cluster_director", "zonal_director"]:
        return role, None
    return role, []

def build_branch_filter(allowed_branches, requested_branch=None):
    """Build a MongoDB branch filter."""
    if requested_branch:
        requested = normalize_branch(requested_branch)
        if allowed_branches is not None and requested not in allowed_branches:
            raise HTTPException(403, "Not authorized for this branch")
        return {"branch": requested}
    if allowed_branches is not None:
        return {"branch": {"$in": allowed_branches}}
    return {}


# Head Office is never a retail walk-in store — it is excluded from every
# walk-in store list, target and per-store breakdown (WALKIN_HO_NAMES imported).


async def list_retail_stores(allowed_branches=None):
    """Canonical retail-store names (from db.masters), HO excluded, optionally
    scoped to the caller's allowed branches. Used to list EVERY store so none
    are hidden just because a target hasn't been set. Branches switched OFF in
    Branch Management (metadata.is_active=False) are excluded everywhere."""
    names = set()
    async for m in db.masters.find(
        {"master_type": "branch", "metadata.is_active": {"$ne": False}},
        {"_id": 0, "value": 1},
    ):
        bn = normalize_branch(m.get("value"))
        if bn and bn not in WALKIN_HO_NAMES:
            names.add(bn)
    if allowed_branches is not None:
        names &= {normalize_branch(b) for b in allowed_branches}
    return sorted(names)


# ── Logger Assignment ────────────────────────────────────

class LoggerAssignment(BaseModel):
    branch: str
    date: Optional[str] = None  # YYYY-MM-DD, defaults to today
    employee_ids: List[str] = Field(min_length=1, max_length=3)

@router.post("/logger-assignment")
async def assign_loggers(body: LoggerAssignment, assigned_by: str = Query(...)):
    """Manager assigns 1-3 employees as walk-in loggers for a branch/date."""
    # Verify assigner is manager+
    assigner = await db.users.find_one({"employee_id": assigned_by}, {"_id": 0, "role": 1})
    if not assigner or assigner.get("role") not in ["manager", "hod", "director", "cluster_director", "zonal_director", "hr", "coo", "md", "chairman", "superadmin"]:
        raise HTTPException(403, "Only managers and above can assign loggers")

    now = datetime.now(timezone.utc)
    uae_now = now + timedelta(hours=4)
    date_str = body.date or uae_now.strftime("%Y-%m-%d")
    branch = normalize_branch(body.branch)

    # Look up employee names
    employees = []
    for eid in body.employee_ids:
        emp = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1})
        if emp:
            employees.append({"employee_id": emp["employee_id"], "name": emp.get("name", eid)})
        else:
            employees.append({"employee_id": eid, "name": eid})

    await db.walk_in_logger_assignments.update_one(
        {"branch": branch, "date": date_str},
        {"$set": {
            "assigned_employees": employees,
            "assigned_by": assigned_by,
            "updated_at": now.isoformat(),
        }, "$setOnInsert": {"created_at": now.isoformat()}},
        upsert=True,
    )

    return {"message": f"{len(employees)} logger(s) assigned for {branch} on {date_str}", "loggers": employees}


@router.get("/logger-assignment")
async def get_logger_assignment(
    branch: str = Query(...),
    date: Optional[str] = None,
):
    """Get assigned loggers for a branch/date."""
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    date_str = date or now.strftime("%Y-%m-%d")

    doc = await db.walk_in_logger_assignments.find_one(
        {"branch": normalize_branch(branch), "date": date_str},
        {"_id": 0}
    )
    return doc or {"branch": normalize_branch(branch), "date": date_str, "assigned_employees": [], "assigned_by": None}


@router.delete("/logger-assignment/{employee_id}")
async def remove_logger(
    employee_id: str,
    branch: str = Query(...),
    date: Optional[str] = None,
    removed_by: str = Query(...),
):
    """Remove a single logger from the assignment."""
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    date_str = date or now.strftime("%Y-%m-%d")

    result = await db.walk_in_logger_assignments.update_one(
        {"branch": normalize_branch(branch), "date": date_str},
        {"$pull": {"assigned_employees": {"employee_id": employee_id}}}
    )
    return {"message": f"Logger {employee_id} removed", "modified": result.modified_count > 0}


@router.get("/is-logger")
async def check_is_logger(employee_id: str = Query(...)):
    """Check if current employee is an assigned logger today. Managers+ always return true."""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "branch_id": 1}
    )
    if not user:
        raise HTTPException(404, "User not found")

    role = user.get("role", "")
    # Managers and above can always enter
    if role in ["manager", "hod", "director", "cluster_director", "zonal_director", "hr", "coo", "md", "chairman", "superadmin"]:
        return {"is_logger": True, "reason": "management_role", "branch": normalize_branch(user.get("branch_id"))}

    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today = now.strftime("%Y-%m-%d")
    branch = normalize_branch(user.get("branch_id"))

    if not branch:
        return {"is_logger": False, "reason": "no_branch"}

    assignment = await db.walk_in_logger_assignments.find_one(
        {"branch": branch, "date": today},
        {"_id": 0, "assigned_employees": 1}
    )
    if assignment:
        assigned_ids = [e["employee_id"] for e in assignment.get("assigned_employees", [])]
        if employee_id in assigned_ids:
            return {"is_logger": True, "reason": "assigned", "branch": branch}

    return {"is_logger": False, "reason": "not_assigned", "branch": branch}


@router.get("/branch-employees")
async def get_branch_employees_for_assignment(
    employee_id: str = Query(...),
    branch: Optional[str] = None,
):
    """Get list of employees in a branch for logger assignment dropdown."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "branch_id": 1})
    if not user:
        raise HTTPException(404, "User not found")

    br = normalize_branch(branch or user.get("branch_id"))
    if not br:
        return {"employees": []}

    employees = [e async for e in db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1})
                 if normalize_branch(e.get("branch_id")) == br]

    return {"branch": br, "employees": [
        {"employee_id": e["employee_id"], "name": e.get("name", e["employee_id"]), "role": e.get("role", "")}
        for e in employees
    ]}


# ── CRUD ────────────────────────────────────────────────

@router.post("", status_code=201)
async def create_walk_in(entry: WalkInEntry, entered_by: str = Query(...)):
    """Create or update a walk-in entry for a specific branch/date/hour."""
    await _check_entry_scope(entered_by, entry.branch)
    doc = entry.dict()
    doc["branch"] = normalize_branch(doc["branch"])
    now = datetime.now(timezone.utc).isoformat()

    result = await db.walk_ins.update_one(
        {"branch": doc["branch"], "date": doc["date"], "hour_slot": doc["hour_slot"]},
        {"$set": {
            "walk_in_count": doc["walk_in_count"],
            "conversion_count": doc["conversion_count"],
            "entered_by": entered_by,
            "source": "manual",
            "updated_at": now,
        }, "$setOnInsert": {"created_at": now}},
        upsert=True
    )
    return {"message": "Walk-in recorded", "upserted": result.upserted_id is not None}


async def _live_hours(branch: str, date: str) -> dict:
    """pt.315 — hours of this branch/date that already carry live keypad counts: {hour: {groups, customers, loggers[]}}."""
    rows = await db.walk_in_live_entries.aggregate([
        {"$match": {"branch": branch, "date": date}},
        {"$group": {"_id": {"h": "$hour_slot", "e": "$employee_id", "n": "$employee_name"}, "groups": {"$sum": 1}, "customers": {"$sum": "$group_size"}}},
    ]).to_list(500)
    out: dict = {}
    for r in rows:
        h = int(r["_id"]["h"])
        slot = out.setdefault(h, {"hour_slot": h, "groups": 0, "customers": 0, "loggers": []})
        slot["groups"] += r["groups"]
        slot["customers"] += r["customers"]
        slot["loggers"].append({"employee_id": r["_id"]["e"], "name": r["_id"]["n"], "groups": r["groups"], "customers": r["customers"]})
    return out


@router.get("/bulk/preview")
async def bulk_preview(branch: str = Query(...), date: str = Query(...), entered_by: str = Query(...)):
    """pt.315 — Bulk Entry Guard: what already exists for this store/day, hour by hour, so the app can warn
    before a Bulk entry overwrites hours that carry live keypad counts."""
    br = normalize_branch(branch)
    await _check_entry_scope(entered_by, br)
    live = await _live_hours(br, date)
    existing = {int(r["hour_slot"]): r for r in await db.walk_ins.find({"branch": br, "date": date}, {"_id": 0}).to_list(48)}
    ids = {str(r.get("entered_by")) for r in existing.values() if r.get("entered_by")}
    names = {u["employee_id"]: u.get("name") async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1})} if ids else {}
    hours = []
    for h in sorted(set(existing) | set(live)):
        e = existing.get(h) or {}
        lv = live.get(h)
        hours.append({"hour_slot": h, "label": f"{h:02d}:00", "walk_in_count": int(e.get("walk_in_count") or 0), "conversion_count": int(e.get("conversion_count") or 0),
                      "entered_by": e.get("entered_by"), "entered_by_name": names.get(str(e.get("entered_by") or "")), "updated_at": e.get("updated_at"),
                      "source": "keypad" if lv else (e.get("source") or "bulk"), "live_groups": (lv or {}).get("groups", 0), "live_customers": (lv or {}).get("customers", 0), "live_loggers": (lv or {}).get("loggers", [])})
    return {"branch": br, "date": date, "hours": hours, "live_hours": sorted(live), "has_live": bool(live),
            "live_total_groups": sum(v["groups"] for v in live.values()), "live_total_customers": sum(v["customers"] for v in live.values())}


@router.post("/bulk", status_code=201)
async def bulk_create_walk_ins(data: BulkWalkInEntry, entered_by: str = Query(...)):
    """Bulk upsert walk-in entries for a full day at a branch."""
    await _check_entry_scope(entered_by, data.branch)
    branch = normalize_branch(data.branch)
    now = datetime.now(timezone.utc).isoformat()
    # pt.315 — Bulk Entry Guard: refuse to overwrite hours that already carry live keypad counts unless force=true
    live = await _live_hours(branch, data.date)
    clashes = []
    for e in data.entries:
        h = int(e.get("hour_slot", 0))
        lv = live.get(h)
        if lv and int(e.get("walk_in_count", 0)) != lv["customers"]:
            clashes.append({"hour_slot": h, "label": f"{h:02d}:00", "live_groups": lv["groups"], "live_customers": lv["customers"], "new_count": int(e.get("walk_in_count", 0)),
                            "loggers": sorted({x["name"] or x["employee_id"] for x in lv["loggers"]})})
    if clashes and not data.force:
        raise HTTPException(status_code=409, detail={"code": "live_counts_exist", "message": f"{len(clashes)} hour(s) already have live keypad counts for {branch} on {data.date}. Confirm to overwrite them.", "clashes": clashes})
    ops = []
    from pymongo import UpdateOne
    for e in data.entries:
        hour = int(e.get("hour_slot", 0))
        ops.append(UpdateOne(
            {"branch": branch, "date": data.date, "hour_slot": hour},
            {"$set": {
                "walk_in_count": int(e.get("walk_in_count", 0)),
                "conversion_count": int(e.get("conversion_count", 0)),
                "entered_by": entered_by,
                "source": "bulk",
                "updated_at": now,
                **({"overwrote_live": {"at": now, "by": entered_by, "live_groups": live[hour]["groups"], "live_customers": live[hour]["customers"]}} if hour in live and any(c["hour_slot"] == hour for c in clashes) else {}),
            }, "$setOnInsert": {"created_at": now}},
            upsert=True
        ))
    if ops:
        result = await db.walk_ins.bulk_write(ops)
        return {"message": f"Saved {len(ops)} entries", "modified": result.modified_count, "upserted": result.upserted_count, "overwritten_live_hours": [c["hour_slot"] for c in clashes]}
    return {"message": "No entries provided"}


@router.get("/entries")
async def get_entries(
    employee_id: str = Query(...),
    branch: Optional[str] = None,
    date: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    """List walk-in entries with filters."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    query = build_branch_filter(allowed, branch)
    if date:
        query["date"] = date
    elif date_from and date_to:
        query["date"] = {"$gte": date_from, "$lte": date_to}

    entries = await db.walk_ins.find(query, {"_id": 0}).sort([("date", -1), ("hour_slot", 1)]).to_list(5000)
    return {"entries": entries, "count": len(entries)}


@router.delete("")
async def delete_entry(branch: str, date: str, hour_slot: int):
    """Delete a specific walk-in entry."""
    result = await db.walk_ins.delete_one({"branch": normalize_branch(branch), "date": date, "hour_slot": hour_slot})
    if result.deleted_count == 0:
        raise HTTPException(404, "Entry not found")
    return {"message": "Deleted"}

# ── Live Counter ────────────────────────────────────────

@router.post("/live-entry", status_code=201)
async def record_live_entry(entry: LiveWalkInEntry):
    """Record a real-time walk-in group entry from the calculator UI."""
    if entry.category not in ("purchase", "scheme"):
        raise HTTPException(400, "Category must be 'purchase' or 'scheme'")

    # Get employee info
    user = await db.users.find_one(
        {"employee_id": entry.employee_id},
        {"_id": 0, "name": 1, "branch_id": 1, "role": 1}
    )
    if not user:
        raise HTTPException(404, "Employee not found")

    branch = normalize_branch(entry.branch or user.get("branch_id", ""))
    if not branch:
        raise HTTPException(400, "Branch not determined")
    await _check_entry_scope(entry.employee_id, branch)

    now = datetime.now(timezone.utc)
    # UAE time for date/hour
    uae_now = now + timedelta(hours=4)
    date_str = uae_now.strftime("%Y-%m-%d")
    hour_slot = uae_now.hour

    # pt.107 — resolve the staff member who attended this group (optional).
    attended_by = (entry.attended_by or "").strip() or None
    attended_by_name = None
    if attended_by:
        att = await db.users.find_one({"employee_id": attended_by}, {"_id": 0, "name": 1})
        attended_by_name = (att or {}).get("name") if att else None

    doc = {
        "employee_id": entry.employee_id,
        "employee_name": user.get("name", entry.employee_id),
        "branch": branch,
        "group_size": entry.group_size,
        "category": entry.category,
        "attended_by": attended_by,
        "attended_by_name": attended_by_name,
        "timestamp": now.isoformat(),
        "date": date_str,
        "hour_slot": hour_slot,
        "created_at": now.isoformat(),
    }
    result = await db.walk_in_live_entries.insert_one(doc)
    entry_id = str(result.inserted_id)

    # Also upsert hourly aggregate in walk_ins for backward compat with analytics
    conversion_inc = entry.group_size if entry.category == "purchase" else 0
    await db.walk_ins.update_one(
        {"branch": branch, "date": date_str, "hour_slot": hour_slot},
        {
            "$inc": {
                "walk_in_count": entry.group_size,
                "conversion_count": conversion_inc,
            },
            "$set": {"updated_at": now.isoformat()},
            "$setOnInsert": {"created_at": now.isoformat(), "entered_by": entry.employee_id, "source": "keypad"},
        },
        upsert=True,
    )

    # Check for rush hour + auto-escalation + unattended SLA — truly fire-and-forget
    # so the save response returns immediately (<100ms) instead of 1-2 seconds.
    async def _background_checks(branch_name: str, emp_name: str):
        try:
            await check_rush_and_alert(branch_name, emp_name)
        except Exception as e:
            logger.warning(f"Rush check failed: {e}")
        try:
            await check_auto_escalation(branch_name)
        except Exception as e:
            logger.warning(f"Auto-escalation check failed: {e}")
        try:
            await check_unattended_sla(branch_name)
        except Exception as e:
            logger.warning(f"Unattended SLA check failed: {e}")

    import asyncio as _asyncio
    _asyncio.create_task(_background_checks(branch, user.get("name", entry.employee_id)))

    return {
        "id": entry_id,
        "branch": branch,
        "group_size": entry.group_size,
        "category": entry.category,
        "timestamp": uae_now.strftime("%I:%M %p"),
        "date": date_str,
    }


@router.delete("/live-entry/{entry_id}")
async def undo_live_entry(entry_id: str, employee_id: str = Query(...)):
    """Undo (delete) a live entry. Also decrements the hourly aggregate."""
    try:
        oid = ObjectId(entry_id)
    except Exception:
        raise HTTPException(400, "Invalid entry ID")

    doc = await db.walk_in_live_entries.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Entry not found")
    if doc.get("employee_id") != employee_id:
        raise HTTPException(403, "Can only undo your own entries")

    # Delete the live entry
    await db.walk_in_live_entries.delete_one({"_id": oid})

    # Decrement hourly aggregate
    conversion_dec = doc["group_size"] if doc["category"] == "purchase" else 0
    await db.walk_ins.update_one(
        {"branch": doc["branch"], "date": doc["date"], "hour_slot": doc["hour_slot"]},
        {"$inc": {
            "walk_in_count": -doc["group_size"],
            "conversion_count": -conversion_dec,
        }},
    )

    return {"message": "Entry undone", "id": entry_id}


@router.get("/live-feed")
async def get_live_feed(
    employee_id: str = Query(...),
    limit: int = Query(15, ge=1, le=50),
):
    """Get recent live entries for the feed display. Shows entries for the employee's branch today."""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "branch_id": 1, "role": 1}
    )
    if not user:
        raise HTTPException(404, "User not found")

    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today = now.strftime("%Y-%m-%d")

    role = user.get("role", "")
    query = {"date": today}
    # Regular employees see their own entries; managers see branch; COO sees all
    if role in ["superadmin", "hr", "coo", "md", "chairman"]:
        pass  # all branches
    elif role in ["manager", "hod", "director", "cluster_director", "zonal_director"]:
        branch = normalize_branch(user.get("branch_id"))
        if branch:
            query["branch"] = branch
    else:
        query["employee_id"] = employee_id

    entries = await db.walk_in_live_entries.find(query).sort("timestamp", -1).limit(limit).to_list(limit)

    feed = []
    for e in entries:
        feed.append({
            "id": str(e["_id"]),
            "employee_id": e.get("employee_id", ""),
            "employee_name": e.get("employee_name", ""),
            "branch": e.get("branch", ""),
            "group_size": e.get("group_size", 0),
            "category": e.get("category", ""),
            "attended_by": e.get("attended_by"),
            "attended_by_name": e.get("attended_by_name"),
            "timestamp": e.get("timestamp", ""),
            "hour_slot": e.get("hour_slot", 0),
        })

    return {"entries": feed, "date": today}


@router.get("/shift-summary")
async def get_shift_summary(
    employee_id: str = Query(...),
    branch: Optional[str] = None,
):
    """Get today's shift summary: total groups, total customers, by category."""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "branch_id": 1, "role": 1}
    )
    if not user:
        raise HTTPException(404, "User not found")

    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today = now.strftime("%Y-%m-%d")

    role = user.get("role", "")
    query = {"date": today}

    if branch:
        query["branch"] = normalize_branch(branch)
    elif role in ["superadmin", "hr", "coo", "md", "chairman"]:
        pass  # all
    else:
        emp_branch = normalize_branch(user.get("branch_id"))
        if emp_branch:
            query["branch"] = emp_branch

    pipeline = [
        {"$match": query},
        {"$group": {
            "_id": {"category": "$category"},
            "groups": {"$sum": 1},
            "customers": {"$sum": "$group_size"},
        }},
    ]
    results = await db.walk_in_live_entries.aggregate(pipeline).to_list(10)

    total_groups = 0
    total_customers = 0
    purchase_groups = 0
    purchase_customers = 0
    scheme_groups = 0
    scheme_customers = 0

    for r in results:
        cat = r["_id"]["category"]
        total_groups += r["groups"]
        total_customers += r["customers"]
        if cat == "purchase":
            purchase_groups = r["groups"]
            purchase_customers = r["customers"]
        elif cat == "scheme":
            scheme_groups = r["groups"]
            scheme_customers = r["customers"]

    # Employee breakdown
    emp_pipeline = [
        {"$match": query},
        {"$group": {
            "_id": {"emp_id": "$employee_id", "emp_name": "$employee_name"},
            "branch": {"$first": "$branch"},
            "groups": {"$sum": 1},
            "customers": {"$sum": "$group_size"},
            "purchase_groups": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, 1, 0]}},
            "purchase_customers": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, "$group_size", 0]}},
            "scheme_groups": {"$sum": {"$cond": [{"$eq": ["$category", "scheme"]}, 1, 0]}},
            "scheme_customers": {"$sum": {"$cond": [{"$eq": ["$category", "scheme"]}, "$group_size", 0]}},
        }},
        {"$sort": {"customers": -1}},
    ]
    emp_results = await db.walk_in_live_entries.aggregate(emp_pipeline).to_list(100)

    employees = []
    for e in emp_results:
        employees.append({
            "employee_id": e["_id"]["emp_id"],
            "employee_name": e["_id"]["emp_name"],
            "branch": e.get("branch"),
            "groups": e["groups"],
            "customers": e["customers"],
            "purchase_groups": e["purchase_groups"],
            "purchase_customers": e["purchase_customers"],
            "scheme_groups": e["scheme_groups"],
            "scheme_customers": e["scheme_customers"],
        })

    # Hourly breakdown for bar chart
    hourly_pipeline = [
        {"$match": query},
        {"$group": {
            "_id": "$hour_slot",
            "groups": {"$sum": 1},
            "customers": {"$sum": "$group_size"},
        }},
        {"$sort": {"_id": 1}},
    ]
    hourly_results = await db.walk_in_live_entries.aggregate(hourly_pipeline).to_list(24)
    hourly_map = {r["_id"]: r for r in hourly_results}

    hourly = []
    for h in range(9, 23):  # Store hours 9 AM to 10 PM
        data = hourly_map.get(h)
        g = data["groups"] if data else 0
        c = data["customers"] if data else 0
        # Format label as compact range
        if h < 12:
            label = f"{h}-{h+1}"
        elif h == 12:
            label = "12-1"
        else:
            label = f"{h-12}-{h-11}"
        hourly.append({
            "hour": h,
            "label": label,
            "groups": g,
            "customers": c,
        })

    # ── Daily Target ──
    # The daily target tracks SHOPPING groups only — SCHEME (installment) customers
    # are NOT counted as a walk-in group (user rule 2026-06-04). Targets are PER
    # RETAIL STORE; non-retail branches (e.g. HO) have no target. For a single-branch
    # viewer we show that store's progress; for an all-branches executive viewer
    # (superadmin/coo/...) we return a per-store breakdown instead of a single bar.
    target_info = None
    targets_breakdown = None

    if "branch" in query:
        # Single-branch scope (store logger/manager/director, or an explicit branch filter)
        tb = query["branch"]
        target_doc = await db.walk_in_targets.find_one({"branch": tb}, {"_id": 0})
        if target_doc and target_doc.get("daily_target", 0) > 0:
            current = purchase_groups  # excludes scheme
            dt = target_doc["daily_target"]
            target_info = {
                "daily_target": dt,
                "current": current,
                "percentage": round((current / dt) * 100, 1) if dt > 0 else 0,
                "branch": tb,
            }
    else:
        # All-branches executive view: per-store breakdown. EVERY retail store is
        # listed (HO excluded) so none is hidden just because no target is set yet.
        targets_breakdown = []
        store_names = await list_retail_stores()
        bp = await db.walk_in_live_entries.aggregate([
            {"$match": {"date": today, "category": "purchase"}},
            {"$group": {"_id": "$branch", "groups": {"$sum": 1}}},
        ]).to_list(200)
        bpmap = {r["_id"]: r["groups"] for r in bp}
        target_docs = await db.walk_in_targets.find({}, {"_id": 0}).to_list(100)
        tmap = {normalize_branch(t["branch"]): t.get("daily_target", 0) for t in target_docs}
        for bn in store_names:
            cur = bpmap.get(bn, 0)
            dt = tmap.get(bn, 0)
            targets_breakdown.append({
                "branch": bn,
                "daily_target": dt,
                "target_set": dt > 0,
                "current": cur,
                "percentage": round((cur / dt) * 100, 1) if dt > 0 else 0,
            })

    return {
        "date": today,
        "total_groups": total_groups,
        "total_customers": total_customers,
        "purchase": {"groups": purchase_groups, "customers": purchase_customers},
        "scheme": {"groups": scheme_groups, "customers": scheme_customers},
        "employees": employees,
        "hourly": hourly,
        "target": target_info,
        "targets_breakdown": targets_breakdown,
    }


# ── Daily Target ────────────────────────────────────────

@router.get("/target")
async def get_walk_in_target(
    branch: str = Query(...),
):
    """Get daily walk-in target for a branch."""
    target = await db.walk_in_targets.find_one(
        {"branch": normalize_branch(branch)},
        {"_id": 0}
    )
    return target or {"branch": normalize_branch(branch), "daily_target": 0, "set_by": None, "updated_at": None}


@router.post("/target")
async def set_walk_in_target(
    body: WalkInTarget,
    employee_id: str = Query(...),
):
    """Set/update daily walk-in target for a branch. Manager sets own branch, COO+ sets any."""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "branch_id": 1, "role": 1, "name": 1}
    )
    if not user:
        raise HTTPException(404, "User not found")

    role = user.get("role", "")
    branch_upper = normalize_branch(body.branch)
    if branch_upper in WALKIN_HO_NAMES:
        raise HTTPException(400, "Head Office is not a walk-in store; it cannot have a walk-in target.")

    # Permission check: branch mgmt for own branch, operational for any
    operational_roles = ["coo", "md", "chairman", "superadmin", "hr"]
    branch_mgmt_roles = ["manager", "hod", "director", "cluster_director", "zonal_director"]

    if role in operational_roles:
        pass  # can set any branch
    elif role in branch_mgmt_roles:
        # v213.171 — A manager/director may set the target for ANY branch they are
        # responsible for: their HR posting (users.branch_id), an assigned_branches
        # entry, OR a branch where they are named Manager/Director in Branch
        # Management (db.masters approver fields). This mirrors get_user_branches so
        # Branch Management is the single source of truth — e.g. the SILVER-MUSSAFAH
        # (BR005) manager set there can set its walk-in target without also being
        # re-posted in Employee Management.
        _, allowed_branches = await get_user_branches(employee_id)
        if allowed_branches is not None and branch_upper not in allowed_branches:
            raise HTTPException(403, "You can only set targets for branches you manage")
    else:
        raise HTTPException(403, "Insufficient permissions")

    now = datetime.now(timezone.utc)
    await db.walk_in_targets.update_one(
        {"branch": branch_upper},
        {"$set": {
            "branch": branch_upper,
            "daily_target": body.daily_target,
            "set_by": employee_id,
            "set_by_name": user.get("name", ""),
            "updated_at": now.isoformat(),
        }},
        upsert=True,
    )
    return {"message": f"Target set to {body.daily_target} groups/day for {branch_upper}", "daily_target": body.daily_target}


# ── Rush Hour Alerts ────────────────────────────────────

@router.get("/rush/settings")
async def get_rush_alert_settings():
    """Get current rush alert tier settings."""
    return await get_rush_settings()


@router.put("/rush/settings")
async def update_rush_alert_settings(settings: dict):
    """Update rush alert tier settings. Expects {tiers: [...]}."""
    if "tiers" not in settings:
        raise HTTPException(400, "Missing 'tiers' array")
    await db.rush_alert_settings.update_one({}, {"$set": settings}, upsert=True)
    return {"message": "Rush settings updated", "tiers": len(settings["tiers"])}


@router.get("/rush/status")
async def get_rush_status(
    employee_id: str = Query(...),
    branch: Optional[str] = None,
):
    """Get current rush status for a branch — is it rush hour right now?"""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "branch_id": 1, "role": 1}
    )
    if not user:
        raise HTTPException(404, "User not found")

    br = normalize_branch(branch or user.get("branch_id"))
    if not br:
        return {"is_rush": False, "level": 0, "staff": None}

    settings = await get_rush_settings()
    now = datetime.now(timezone.utc)
    uae_now = now + timedelta(hours=4)
    today = uae_now.strftime("%Y-%m-%d")
    active_rush = None

    for tier in reversed(settings.get("tiers", [])):
        window = timedelta(minutes=tier["window_minutes"])
        cutoff = now - window
        count = await db.walk_in_live_entries.count_documents({
            "branch": br,
            "date": today,
            "timestamp": {"$gte": cutoff.isoformat()},
        })
        if count >= tier["groups"]:
            active_rush = {"level": tier["level"], "label": tier["label"], "groups": count, "window": tier["window_minutes"]}
            break

    staff = await get_branch_staff_count(br)

    # Recent alerts for this branch today
    recent_alerts = await db.rush_alerts.find(
        {"branch": br, "date": today},
        {"_id": 0, "level": 1, "label": 1, "groups_count": 1, "created_at": 1, "staff_present": 1, "staff_total": 1}
    ).sort("created_at", -1).limit(5).to_list(5)

    return {
        "branch": br,
        "is_rush": active_rush is not None,
        "rush": active_rush,
        "staff": staff,
        "recent_alerts": recent_alerts,
    }


@router.get("/rush/history")
async def get_rush_history(
    employee_id: str = Query(...),
    date: Optional[str] = None,
    branch: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
):
    """Get rush alert history."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    query = build_branch_filter(allowed, branch)
    if date:
        query["date"] = date

    alerts = await db.rush_alerts.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    return {"alerts": alerts, "count": len(alerts)}


# ── Escalation Settings ──────────────────────────────────

VALID_ESCALATION_ROLES = ["superadmin", "coo", "md", "chairman", "hr", "director", "cluster_director", "zonal_director", "manager", "hod"]

async def _check_escalation_access(employee_id: str):
    """Check if user has permission to edit escalation settings."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not user:
        raise HTTPException(404, "User not found")
    # Full-access owners (superadmin + allowlisted owner ids e.g. 007) can ALWAYS edit.
    if is_full_access(employee_id, user.get("role", "")):
        return user
    esc = await get_escalation_settings()
    allowed_roles = esc.get("editable_by_roles", ["superadmin", "coo"])
    if user["role"] not in allowed_roles:
        raise HTTPException(403, f"Only {', '.join(allowed_roles)} can edit escalation settings")
    return user


@router.get("/escalation/settings")
async def get_escalation_config(employee_id: str = Query(...)):
    """Get full escalation settings (rush tiers + auto-escalation + SLA)."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not user:
        raise HTTPException(404, "User not found")
    settings = await get_escalation_settings()
    settings["can_edit"] = is_full_access(employee_id, user.get("role", "")) or (
        user["role"] in settings.get("editable_by_roles", ["superadmin", "coo"])
    )
    return settings


@router.put("/escalation/settings")
async def update_escalation_config(body: dict, employee_id: str = Query(...)):
    """Update escalation settings. RBAC-gated."""
    await _check_escalation_access(employee_id)

    # Validate rush_tiers
    if "rush_tiers" in body:
        for tier in body["rush_tiers"]:
            if not all(k in tier for k in ["level", "groups", "window_minutes", "notify_roles", "cooldown_minutes", "label"]):
                raise HTTPException(400, "Invalid tier: missing required fields")
            tier.setdefault("enabled", True)

    # Validate auto_escalation
    if "auto_escalation" in body:
        ae = body["auto_escalation"]
        if "persist_minutes" not in ae or "enabled" not in ae:
            raise HTTPException(400, "auto_escalation requires 'enabled' and 'persist_minutes'")

    # Validate unattended_sla
    if "unattended_sla" in body:
        sla = body["unattended_sla"]
        if not all(k in sla for k in ["enabled", "threshold_minutes", "notify_roles", "cooldown_minutes"]):
            raise HTTPException(400, "unattended_sla missing required fields")

    # Validate editable_by_roles
    if "editable_by_roles" in body:
        for role in body["editable_by_roles"]:
            if role not in VALID_ESCALATION_ROLES:
                raise HTTPException(400, f"Invalid role: {role}")
        if "superadmin" not in body["editable_by_roles"]:
            body["editable_by_roles"].append("superadmin")  # superadmin always has access

    # Merge with existing
    current = await get_escalation_settings()
    updated = {**current, **body}
    updated.pop("can_edit", None)

    await db.escalation_settings.update_one({}, {"$set": updated}, upsert=True)

    # Also sync to legacy rush_alert_settings for backward compat
    if "rush_tiers" in body:
        await db.rush_alert_settings.update_one(
            {}, {"$set": {"tiers": body["rush_tiers"]}}, upsert=True
        )

    return {"message": "Escalation settings updated", "settings": updated}


@router.put("/escalation/settings/tier")
async def upsert_escalation_tier(body: dict, employee_id: str = Query(...)):
    """Add or update a single rush tier."""
    await _check_escalation_access(employee_id)
    required = ["level", "groups", "window_minutes", "notify_roles", "cooldown_minutes", "label"]
    if not all(k in body for k in required):
        raise HTTPException(400, f"Missing fields: {required}")

    body.setdefault("enabled", True)
    settings = await get_escalation_settings()
    tiers = settings.get("rush_tiers", [])

    # Update existing or append
    found = False
    for i, t in enumerate(tiers):
        if t["level"] == body["level"]:
            tiers[i] = body
            found = True
            break
    if not found:
        tiers.append(body)
    tiers.sort(key=lambda x: x["level"])

    settings["rush_tiers"] = tiers
    settings.pop("can_edit", None)
    await db.escalation_settings.update_one({}, {"$set": settings}, upsert=True)
    await db.rush_alert_settings.update_one({}, {"$set": {"tiers": tiers}}, upsert=True)
    return {"message": f"Tier {body['level']} {'updated' if found else 'added'}", "tiers": tiers}


@router.delete("/escalation/settings/tier/{level}")
async def delete_escalation_tier(level: int, employee_id: str = Query(...)):
    """Delete a rush tier by level."""
    await _check_escalation_access(employee_id)
    settings = await get_escalation_settings()
    tiers = [t for t in settings.get("rush_tiers", []) if t["level"] != level]
    if len(tiers) == len(settings.get("rush_tiers", [])):
        raise HTTPException(404, f"Tier level {level} not found")

    settings["rush_tiers"] = tiers
    settings.pop("can_edit", None)
    await db.escalation_settings.update_one({}, {"$set": settings}, upsert=True)
    await db.rush_alert_settings.update_one({}, {"$set": {"tiers": tiers}}, upsert=True)
    return {"message": f"Tier {level} deleted", "remaining_tiers": len(tiers)}


async def check_unattended_sla(branch: str):
    """Check if walk-in groups have gone unattended beyond the SLA threshold."""
    from helpers.notifications import create_bulk_notifications
    esc = await get_escalation_settings()
    sla = esc.get("unattended_sla", {})
    if not sla.get("enabled"):
        return

    threshold = sla.get("threshold_minutes", 5)
    cooldown = sla.get("cooldown_minutes", 15)
    notify_roles = sla.get("notify_roles", ["manager"])
    now = datetime.now(timezone.utc)
    uae_now = now + timedelta(hours=4)
    today = uae_now.strftime("%Y-%m-%d")
    cutoff = now - timedelta(minutes=threshold)

    # Find entries older than threshold that have NO purchase/scheme follow-up
    old_entries = await db.walk_in_live_entries.find({
        "branch": branch,
        "date": today,
        "timestamp": {"$lte": cutoff.isoformat()},
        "category": {"$exists": True},
    }, {"_id": 0, "timestamp": 1, "group_size": 1}).sort("timestamp", -1).limit(20).to_list(20)

    if not old_entries:
        return

    # Check cooldown — don't re-alert within cooldown period
    last_sla_alert = await db.rush_alerts.find_one(
        {"branch": branch, "level": "sla_unattended", "date": today},
        sort=[("created_at", -1)]
    )
    if last_sla_alert:
        last_time = datetime.fromisoformat(last_sla_alert["created_at"])
        if (now - last_time).total_seconds() < cooldown * 60:
            return

    # Find recipients (pt.291 — store team from Branch Management)
    recipients = await _tier_recipients(branch, notify_roles)

    if recipients:
        total_groups = len(old_entries)
        msg = f"SLA Alert: {total_groups} walk-in groups at {branch} may be unattended (>{threshold} min without follow-up)"
        await create_bulk_notifications(
            employee_ids=list(set(recipients)),
            title=f"Unattended Walk-Ins — {branch}",
            message=msg,
            notification_type="sla_alert",
            reference_type="walk_in_sla",
            reference_id=f"{branch}_{today}_sla"
        )
        await db.rush_alerts.insert_one({
            "branch": branch,
            "level": "sla_unattended",
            "label": "Unattended SLA",
            "groups_count": total_groups,
            "window_minutes": threshold,
            "staff_present": 0,
            "staff_total": 0,
            "recipients": list(set(recipients)),
            "triggered_by": "system_auto",
            "created_at": now.isoformat(),
            "date": today,
        })


async def check_auto_escalation(branch: str):
    """If rush persists beyond auto_escalation.persist_minutes, escalate to next tier."""
    from helpers.notifications import create_bulk_notifications
    esc = await get_escalation_settings()
    ae = esc.get("auto_escalation", {})
    if not ae.get("enabled"):
        return

    persist_minutes = ae.get("persist_minutes", 15)
    tiers = [t for t in esc.get("rush_tiers", []) if t.get("enabled", True)]
    tiers.sort(key=lambda x: x["level"])
    if len(tiers) < 2:
        return

    now = datetime.now(timezone.utc)
    uae_now = now + timedelta(hours=4)
    today = uae_now.strftime("%Y-%m-%d")

    # Find the most recent rush alert for this branch today
    last_alert = await db.rush_alerts.find_one(
        {"branch": branch, "date": today, "level": {"$type": "int"}},
        sort=[("created_at", -1)]
    )
    if not last_alert:
        return

    last_level = last_alert["level"]
    last_time = datetime.fromisoformat(last_alert["created_at"])
    elapsed = (now - last_time).total_seconds() / 60

    if elapsed < persist_minutes:
        return

    # Check if rush is still active at the current level
    current_tier = next((t for t in tiers if t["level"] == last_level), None)
    if not current_tier:
        return

    window = timedelta(minutes=current_tier["window_minutes"])
    cutoff = now - window
    count = await db.walk_in_live_entries.count_documents({
        "branch": branch,
        "date": today,
        "timestamp": {"$gte": cutoff.isoformat()},
    })
    if count < current_tier["groups"]:
        return  # Rush has subsided

    # Find next tier to escalate to
    next_tier = next((t for t in tiers if t["level"] > last_level), None)
    if not next_tier:
        return  # Already at highest tier

    # Check cooldown for auto-escalation
    auto_alert = await db.rush_alerts.find_one(
        {"branch": branch, "date": today, "level": next_tier["level"], "triggered_by": "auto_escalation"},
        sort=[("created_at", -1)]
    )
    if auto_alert:
        auto_time = datetime.fromisoformat(auto_alert["created_at"])
        if (now - auto_time).total_seconds() < next_tier["cooldown_minutes"] * 60:
            return

    # Escalate: notify next tier's roles (pt.291 — store team from Branch Management)
    recipients = await _tier_recipients(branch, next_tier["notify_roles"])

    if recipients:
        staff = await get_branch_staff_count(branch)
        time_str = uae_now.strftime("%I:%M %p")
        msg = (
            f"AUTO-ESCALATION: {next_tier['label']} at {branch}! "
            f"Rush has persisted for {int(elapsed)} min. {count} groups active. "
            f"Staff: {staff['checked_in']}/{staff['total_assigned']}. Time: {time_str}"
        )
        await create_bulk_notifications(
            employee_ids=list(set(recipients)),
            title=f"Auto-Escalation: {next_tier['label']} — {branch}",
            message=msg,
            notification_type="rush_alert",
            reference_type="walk_in_rush_auto",
            reference_id=f"{branch}_{today}_auto_{next_tier['level']}"
        )
        await db.rush_alerts.insert_one({
            "branch": branch,
            "level": next_tier["level"],
            "label": f"Auto: {next_tier['label']}",
            "groups_count": count,
            "window_minutes": current_tier["window_minutes"],
            "staff_present": staff["checked_in"],
            "staff_total": staff["total_assigned"],
            "recipients": list(set(recipients)),
            "triggered_by": "auto_escalation",
            "created_at": now.isoformat(),
            "date": today,
        })
        logger.info(f"Auto-escalated {branch} from level {last_level} to {next_tier['level']}")

@router.get("/bill-linking/daily")
async def bill_linking_daily(
    employee_id: str = Query(...),
    date: Optional[str] = None,
    branch: Optional[str] = None,
):
    """Compare walk-in purchase entries vs actual sales invoices for a date."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    if not date:
        now = datetime.now(timezone.utc) + timedelta(hours=4)
        date = now.strftime("%Y-%m-%d")

    # ── Walk-in groups by branch (ALL groups — the purchase tag is only an intent) ──
    wi_match = build_branch_filter(allowed, branch)
    wi_match["date"] = date
    wi_results = await db.walk_in_live_entries.aggregate([
        {"$match": wi_match},
        {"$group": {
            "_id": "$branch",
            "groups": {"$sum": 1},
            "customers": {"$sum": "$group_size"},
            "purchase_groups": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, 1, 0]}},
        }},
    ]).to_list(100)
    wi_by_branch = {r["_id"]: r for r in wi_results if r.get("_id")}

    # ── Net bills by branch (unique invoices, returns excluded) ──
    inv_by_branch = {b: {"bills": c["bills"], "amount": c["amount"]} for (d, b), c in (await _wi_bill_cells(date, allowed, branch)).items() if c["bills"]}
    latest_bill = await _latest_invoice_date()
    bills_pending = (latest_bill is None) or (date > latest_bill)

    # ── Combine by branch (exclude branches switched OFF in Branch Management) ──
    from routes.sales_dashboard.core import get_inactive_branch_aliases
    from helpers.branch_scope import normalize_branch as _nbr
    _inactive = {_nbr(b) for b in await get_inactive_branch_aliases()}
    all_branches = {
        b for b in (set(wi_by_branch.keys()) | set(inv_by_branch.keys()))
        if _nbr(b) not in _inactive and b not in WALKIN_HO_NAMES
    }
    branch_comparison = []
    total_wi_groups = total_wi_customers = total_purchase = total_bills = total_untracked = 0
    total_amount = 0.0
    for br in sorted(all_branches):
        wi = wi_by_branch.get(br, {"groups": 0, "customers": 0, "purchase_groups": 0})
        inv = inv_by_branch.get(br, {"bills": 0, "amount": 0.0})
        g, b = wi["groups"], inv["bills"]
        if g == 0:
            total_untracked += b
        total_wi_groups += g
        total_wi_customers += wi["customers"]
        total_purchase += wi["purchase_groups"]
        total_bills += b
        total_amount += inv["amount"]
        branch_comparison.append({
            "branch": br,
            "walk_in_groups": g,
            "walk_in_customers": wi["customers"],
            "purchase_groups": wi["purchase_groups"],
            "bills": b,
            "bill_amount": round(inv["amount"], 2),
            "gap": g - b,
            "match_rate": round(b / g * 100, 1) if g > 0 else 0,
            "conversion_rate": None if bills_pending else _conv(b, g),
            "no_bill_walk_ins": max(g - b, 0),
            "bills_without_walk_in": max(b - g, 0),
        })

    # ── Staff breakdown: walk-ins tagged to the attending salesperson vs their bills ──
    att_rows = await db.walk_in_live_entries.aggregate([
        {"$match": wi_match},
        {"$group": {
            "_id": "$attended_by",
            "name": {"$last": "$attended_by_name"},
            "groups": {"$sum": 1},
            "customers": {"$sum": "$group_size"},
        }},
    ]).to_list(300)
    inv_match = build_branch_filter(allowed, branch)
    inv_match["date"] = date
    inv_match["is_return"] = {"$ne": True}
    inv_rows = await db.sales_invoices.aggregate([
        {"$match": inv_match},
        {"$group": {"_id": {"sp": "$sales_person", "inv": "$invoice_no"}, "amt": {"$sum": "$sales_amount"}}},
        {"$group": {"_id": "$_id.sp", "bills": {"$sum": 1}, "amount": {"$sum": "$amt"}}},
    ]).to_list(2000)
    from helpers.salesperson_match import resolve_salesperson_codes
    resolved = await resolve_salesperson_codes(db, [r["_id"] for r in inv_rows if r.get("_id")])
    staff: Dict[str, dict] = {}
    unmatched_names = []
    untagged = None
    for a in att_rows:
        eid = a["_id"]
        rec = {"employee_id": eid or "", "employee_name": a.get("name") or eid or "Not tagged to staff",
               "walk_in_groups": a["groups"], "walk_in_customers": a["customers"], "bills": 0, "bill_amount": 0.0}
        if eid:
            staff[eid] = rec
        else:
            untagged = rec
    for r in inv_rows:
        sp = r.get("_id")
        info = resolved.get(sp) if sp else None
        if info and info.get("code"):
            rec = staff.setdefault(info["code"], {"employee_id": info["code"], "employee_name": info.get("name") or info["code"],
                                                   "walk_in_groups": 0, "walk_in_customers": 0, "bills": 0, "bill_amount": 0.0})
            rec["bills"] += r["bills"]
            rec["bill_amount"] = round(rec["bill_amount"] + (r.get("amount") or 0), 2)
        else:
            unmatched_names.append({"sales_name": sp or "(blank)", "bills": r["bills"], "amount": round(r.get("amount") or 0, 2)})
    employees = []
    for rec in staff.values():
        g, b = rec["walk_in_groups"], rec["bills"]
        rec["gap"] = g - b
        rec["conversion_rate"] = None if bills_pending else _conv(b, g)
        employees.append(rec)
    employees.sort(key=lambda x: (-x["walk_in_groups"], -x["bills"]))
    if untagged:
        untagged.update({"gap": untagged["walk_in_groups"], "conversion_rate": None})
        employees.append(untagged)
    unmatched_names.sort(key=lambda x: -x["bills"])

    return {
        "date": date,
        "summary": {
            "walk_in_groups": total_wi_groups,
            "walk_in_customers": total_wi_customers,
            "purchase_groups": total_purchase,
            "total_bills": total_bills,
            "total_bill_amount": round(total_amount, 2),
            "gap": total_wi_groups - total_bills,
            "match_rate": round(total_bills / total_wi_groups * 100, 1) if total_wi_groups > 0 else 0,
            "conversion_rate": None if bills_pending else _conv(total_bills - total_untracked, total_wi_groups),
            "no_bill_walk_ins": sum(x["no_bill_walk_ins"] for x in branch_comparison),
            "bills_without_walk_in": sum(x["bills_without_walk_in"] for x in branch_comparison),
            "bills_pending": bills_pending,
            "latest_bill_date": latest_bill,
            "unmatched_bills": sum(u["bills"] for u in unmatched_names),
        },
        "branches": branch_comparison,
        "employees": employees,
        "unmatched_names": unmatched_names,
    }


@router.get("/analytics/staff-conversion")
async def staff_conversion(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
    branch: Optional[str] = None,
):
    """pt.107 — Per-staff Attended → Billed → Conversion%.
    'Attended' = walk-in groups the store logger tagged to that staff member;
    'Billed' = distinct sales invoices whose salesperson resolves to that staff
    member — over the same period + branch scope."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    # ── Attended: walk-in groups tagged to a staff member ──
    wi_match = build_branch_filter(allowed, branch)
    wi_match["date"] = {"$gte": date_from, "$lte": date_to}
    wi_match["attended_by"] = {"$ne": None}
    att_pipeline = [
        {"$match": wi_match},
        {"$group": {
            "_id": "$attended_by",
            "name": {"$last": "$attended_by_name"},
            "attended_groups": {"$sum": 1},
            "attended_customers": {"$sum": "$group_size"},
            "purchase_groups": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, 1, 0]}},
        }},
    ]
    att_rows = await db.walk_in_live_entries.aggregate(att_pipeline).to_list(500)

    # ── Billed: distinct invoices per salesperson ──
    inv_match = build_branch_filter(allowed, branch)
    inv_match["date"] = {"$gte": date_from, "$lte": date_to}
    inv_match["is_return"] = {"$ne": True}
    inv_pipeline = [
        {"$match": inv_match},
        {"$group": {"_id": {"sp": "$sales_person", "inv": "$invoice_no"}, "amt": {"$sum": "$sales_amount"}}},
        {"$group": {"_id": "$_id.sp", "bills": {"$sum": 1}, "amount": {"$sum": "$amt"}}},
    ]
    inv_rows = await db.sales_invoices.aggregate(inv_pipeline).to_list(2000)

    from helpers.salesperson_match import resolve_salesperson_codes
    sp_names = [r["_id"] for r in inv_rows if r.get("_id")]
    resolved = await resolve_salesperson_codes(db, sp_names)
    billed_by_emp: Dict[str, dict] = {}
    unmatched_bills = 0
    unmatched_amount = 0.0
    unmatched_rows: List[dict] = []
    for r in inv_rows:
        sp = r.get("_id")
        info = resolved.get(sp) if sp else None
        if info and info.get("code"):
            eid = info["code"]
            cur = billed_by_emp.setdefault(eid, {"bills": 0, "amount": 0.0, "name": info.get("name")})
            cur["bills"] += r["bills"]
            cur["amount"] += r.get("amount") or 0
        else:
            unmatched_bills += r["bills"]
            unmatched_amount += r.get("amount") or 0
            if sp:
                unmatched_rows.append({"sales_name": sp, "bills": r["bills"], "amount": round(r.get("amount") or 0, 2)})
    unmatched_names = await _alias_suggestions(unmatched_rows, allowed, branch)

    # ── Merge attended + billed per staff ──
    staff: Dict[str, dict] = {}
    for a in att_rows:
        eid = a["_id"]
        staff[eid] = {
            "employee_id": eid, "employee_name": a.get("name") or eid,
            "attended_groups": a["attended_groups"], "attended_customers": a["attended_customers"],
            "purchase_groups": a["purchase_groups"], "bills": 0, "bill_amount": 0.0,
        }
    for eid, b in billed_by_emp.items():
        s = staff.get(eid)
        if not s:
            s = staff[eid] = {
                "employee_id": eid, "employee_name": b.get("name") or eid,
                "attended_groups": 0, "attended_customers": 0, "purchase_groups": 0,
                "bills": 0, "bill_amount": 0.0,
            }
        s["bills"] = b["bills"]
        s["bill_amount"] = round(b["amount"], 2)

    rows = []
    for s in staff.values():
        att = s["attended_groups"]
        s["conversion_rate"] = round(s["bills"] / att * 100, 1) if att > 0 else None
        s["gap"] = att - s["bills"]
        # pt.108.1 — conversion% is only trustworthy when tagged attends cover the
        # bills. If bills exceed tagged attends, tagging simply hasn't caught up,
        # so we mark it low-coverage and the UI shows "—" instead of an absurd %.
        s["coverage_low"] = bool(att > 0 and s["bills"] > att)
        # pt.108 — coaching flag: attended a meaningful number but converted few.
        s["needs_coaching"] = bool(att >= 5 and not s["coverage_low"] and s["conversion_rate"] is not None and s["conversion_rate"] < 30)
        rows.append(s)
    rows.sort(key=lambda x: (x["attended_groups"], x["bills"]), reverse=True)

    # pt.108 — leaderboard: rank by conversion% among staff with enough attended
    # AND sane coverage (skip >100% artifacts so nobody is crowned on noise).
    ranked = sorted(
        [r for r in rows if r["attended_groups"] >= 3 and not r["coverage_low"] and r["conversion_rate"] is not None],
        key=lambda x: (x["conversion_rate"], x["bills"]), reverse=True,
    )
    for i, r in enumerate(ranked):
        r["rank"] = i + 1
    top_closer = ranked[0] if ranked else None
    coaching = [r for r in rows if r["needs_coaching"]]

    tot_att = sum(s["attended_groups"] for s in rows)
    tot_att_cust = sum(s["attended_customers"] for s in rows)
    tot_bills = sum(s["bills"] for s in rows)
    coverage_low = bool(tot_att > 0 and tot_bills > tot_att) or tot_att == 0
    return {
        "date_from": date_from,
        "date_to": date_to,
        "branch": branch or "All in scope",
        "summary": {
            "total_attended_groups": tot_att,
            "total_attended_customers": tot_att_cust,
            "total_bills_matched": tot_bills,
            "unmatched_bills": unmatched_bills,
            "overall_conversion": (round(tot_bills / tot_att * 100, 1) if tot_att > 0 else None),
            "coverage_low": coverage_low,
            "top_closer": ({"employee_id": top_closer["employee_id"], "employee_name": top_closer["employee_name"], "conversion_rate": top_closer["conversion_rate"], "bills": top_closer["bills"], "attended_groups": top_closer["attended_groups"]} if top_closer else None),
            "coaching_count": len(coaching),
        },
        "staff": rows,
        "unmatched_names": unmatched_names,
    }


async def _alias_suggestions(rows: List[dict], allowed, branch) -> List[dict]:
    """pt.290 — for invoice salesperson names that resolve to nobody, suggest the
    closest active staff (same store scope first) so HR/directors can map them in one tap."""
    if not rows:
        return []
    import difflib
    from helpers.salesperson_match import normalize_person_name
    q = {"is_active": {"$ne": False}}
    scope = build_branch_filter(allowed, branch)
    if scope.get("branch"):
        q["branch_id"] = scope["branch"]
    emps = await db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1}).to_list(1000)
    if len(emps) < 5:  # tiny scope → widen to every active retail employee
        emps = await db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1}).to_list(1000)
    index = [(e, normalize_person_name(e.get("name") or "")) for e in emps if e.get("name")]
    out = []
    for r in sorted(rows, key=lambda x: -x["bills"]):
        key = normalize_person_name(r["sales_name"])
        toks = set(key.split())
        scored = []
        for e, n in index:
            ratio = difflib.SequenceMatcher(None, key, n).ratio()
            overlap = len(toks & set(n.split()))
            first = difflib.SequenceMatcher(None, key.split()[0] if key else "", n.split()[0] if n else "").ratio()
            score = max(ratio, first * 0.9) + 0.15 * overlap
            if score >= 0.55:
                scored.append((score, e))
        scored.sort(key=lambda x: -x[0])
        out.append({**r, "suggestions": [
            {"employee_id": e["employee_id"], "name": e["name"], "branch_id": e.get("branch_id"), "score": round(sc, 2)}
            for sc, e in scored[:3]
        ]})
    return out


@router.get("/analytics/my-conversion")
async def my_conversion(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
):
    """pt.108 — a single staff member's OWN Attended → Billed → Conversion%.
    No analytics permission needed: anyone can see their own numbers."""
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    if not u:
        raise HTTPException(404, "User not found")

    att_agg = await db.walk_in_live_entries.aggregate([
        {"$match": {"attended_by": employee_id, "date": {"$gte": date_from, "$lte": date_to}}},
        {"$group": {"_id": None, "groups": {"$sum": 1}, "customers": {"$sum": "$group_size"},
                    "purchase_groups": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, 1, 0]}}}},
    ]).to_list(1)
    attended_groups = att_agg[0]["groups"] if att_agg else 0
    attended_customers = att_agg[0]["customers"] if att_agg else 0
    purchase_groups = att_agg[0]["purchase_groups"] if att_agg else 0

    # Bills billed under this person's salesperson code(s).
    from helpers.salesperson_match import resolve_salesperson_codes
    inv_rows = await db.sales_invoices.aggregate([
        {"$match": {"date": {"$gte": date_from, "$lte": date_to}, "is_return": {"$ne": True}}},
        {"$group": {"_id": {"sp": "$sales_person", "inv": "$invoice_no"}, "amt": {"$sum": "$sales_amount"}}},
        {"$group": {"_id": "$_id.sp", "bills": {"$sum": 1}, "amount": {"$sum": "$amt"}}},
    ]).to_list(3000)
    resolved = await resolve_salesperson_codes(db, [r["_id"] for r in inv_rows if r.get("_id")])
    bills = 0
    bill_amount = 0.0
    for r in inv_rows:
        info = resolved.get(r["_id"]) if r.get("_id") else None
        if info and info.get("code") == employee_id:
            bills += r["bills"]
            bill_amount += r.get("amount") or 0

    return {
        "employee_id": employee_id,
        "employee_name": u.get("name", employee_id),
        "date_from": date_from,
        "date_to": date_to,
        "attended_groups": attended_groups,
        "attended_customers": attended_customers,
        "purchase_groups": purchase_groups,
        "bills": bills,
        "bill_amount": round(bill_amount, 2),
        "conversion_rate": round(bills / attended_groups * 100, 1) if attended_groups > 0 else None,
        "coverage_low": bool(attended_groups > 0 and bills > attended_groups) or attended_groups == 0,
    }


@router.get("/bill-linking/range")
async def bill_linking_range(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
    branch: Optional[str] = None,
):
    """Compare walk-in purchase entries vs invoices over a date range, by date."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    # Walk-in groups by date
    wi_match = build_branch_filter(allowed, branch)
    wi_match["category"] = "purchase"
    wi_match["date"] = {"$gte": date_from, "$lte": date_to}

    wi_pipeline = [
        {"$match": wi_match},
        {"$group": {
            "_id": "$date",
            "groups": {"$sum": 1},
            "customers": {"$sum": "$group_size"},
        }},
        {"$sort": {"_id": 1}},
    ]
    wi_results = await db.walk_in_live_entries.aggregate(wi_pipeline).to_list(400)

    # Invoice bills by date
    inv_match = build_branch_filter(allowed, branch)
    inv_match["date"] = {"$gte": date_from, "$lte": date_to}
    inv_match["is_return"] = {"$ne": True}

    inv_pipeline = [
        {"$match": inv_match},
        {"$group": {
            "_id": "$date",
            "unique_invoices": {"$addToSet": "$invoice_no"},
            "total_amount": {"$sum": "$sales_amount"},
        }},
        {"$sort": {"_id": 1}},
    ]
    inv_results = await db.sales_invoices.aggregate(inv_pipeline).to_list(400)

    wi_by_date = {r["_id"]: {"groups": r["groups"], "customers": r["customers"]} for r in wi_results}
    inv_by_date = {r["_id"]: {"bills": len(r["unique_invoices"]), "amount": round(r["total_amount"], 2)} for r in inv_results}

    all_dates = sorted(set(list(wi_by_date.keys()) + list(inv_by_date.keys())))
    daily = []
    total_groups = 0
    total_bills = 0
    total_amount = 0

    for d in all_dates:
        wi = wi_by_date.get(d, {"groups": 0, "customers": 0})
        inv = inv_by_date.get(d, {"bills": 0, "amount": 0})
        gap = wi["groups"] - inv["bills"]
        match_rate = round((inv["bills"] / wi["groups"] * 100), 1) if wi["groups"] > 0 else 0
        total_groups += wi["groups"]
        total_bills += inv["bills"]
        total_amount += inv["amount"]
        daily.append({
            "date": d,
            "walk_in_groups": wi["groups"],
            "walk_in_customers": wi["customers"],
            "bills": inv["bills"],
            "bill_amount": inv["amount"],
            "gap": gap,
            "match_rate": match_rate,
        })

    overall_match = round((total_bills / total_groups * 100), 1) if total_groups > 0 else 0

    return {
        "date_from": date_from,
        "date_to": date_to,
        "summary": {
            "total_groups": total_groups,
            "total_bills": total_bills,
            "total_amount": round(total_amount, 2),
            "gap": total_groups - total_bills,
            "match_rate": overall_match,
        },
        "daily": daily,
    }


# ── pt.290 — real conversion = bills ÷ walk-in groups (mirrors the WhatsApp report) ──
# Cells are (date, branch). A cell is "tracked" when walk-ins were logged there that
# day; bills on untracked cells (store/day nobody logged, or before tracking started)
# are reported separately and never inflate the conversion %.

async def _latest_invoice_date() -> Optional[str]:
    doc = await db.sales_invoices.find_one({"is_return": {"$ne": True}}, {"_id": 0, "date": 1}, sort=[("date", -1)])
    return (doc or {}).get("date")


async def _wi_bill_cells(date_q, allowed, branch) -> Dict[tuple, dict]:
    match = build_branch_filter(allowed, branch)
    cells: Dict[tuple, dict] = {}
    for r in await db.walk_in_live_entries.aggregate([
        {"$match": {**match, "date": date_q}},
        {"$group": {"_id": {"d": "$date", "b": "$branch"}, "groups": {"$sum": 1}}},
    ]).to_list(20000):
        k = (r["_id"]["d"], r["_id"]["b"])
        if (k[1] or "").upper() in WALKIN_HO_NAMES:
            continue
        cells.setdefault(k, {"groups": 0, "bills": 0, "amount": 0.0})["groups"] += int(r["groups"])
    for r in await db.sales_invoices.aggregate([
        {"$match": {**match, "date": date_q, "is_return": {"$ne": True}}},
        {"$group": {"_id": {"d": "$date", "b": "$branch", "inv": "$invoice_no"}, "amt": {"$sum": "$sales_amount"}}},
        {"$group": {"_id": {"d": "$_id.d", "b": "$_id.b"}, "bills": {"$sum": 1}, "amount": {"$sum": "$amt"}}},
    ]).to_list(20000):
        k = (r["_id"]["d"], r["_id"]["b"])
        if (k[1] or "").upper() in WALKIN_HO_NAMES:
            continue
        c = cells.setdefault(k, {"groups": 0, "bills": 0, "amount": 0.0})
        c["bills"] += int(r["bills"])
        c["amount"] += float(r.get("amount") or 0)
    return cells


def _conv(bills: int, groups: int) -> Optional[float]:
    return round(bills / groups * 100, 1) if groups > 0 else None


def _rollup(cells: Dict[tuple, dict], key_fn, pending_fn) -> Dict[str, dict]:
    """Roll (date, branch) cells up by key_fn → walk-ins, bills, conversion."""
    out: Dict[str, dict] = {}
    for (d, b), c in cells.items():
        k = key_fn(d, b)
        if k is None:
            continue
        it = out.setdefault(k, {"groups": 0, "bills": 0, "bills_untracked": 0, "bill_amount": 0.0, "_settled_groups": 0, "_settled_bills": 0, "bills_pending": True})
        pending = pending_fn(d)
        it["groups"] += c["groups"]
        it["bill_amount"] = round(it["bill_amount"] + c["amount"], 2)
        if c["groups"] > 0:
            it["bills"] += c["bills"]
            if not pending:
                it["bills_pending"] = False
                it["_settled_groups"] += c["groups"]
                it["_settled_bills"] += c["bills"]
        else:
            it["bills_untracked"] += c["bills"]
    for it in out.values():
        sg, sb = it.pop("_settled_groups"), it.pop("_settled_bills")
        it["bill_conv_rate"] = None if it["bills_pending"] else _conv(sb, sg)
    return out


def _bill_fields(item: Optional[dict], pending: bool = False) -> dict:
    if item:
        return {k: item[k] for k in ("groups", "bills", "bills_untracked", "bill_amount", "bill_conv_rate", "bills_pending")}
    return {"groups": 0, "bills": 0, "bills_untracked": 0, "bill_amount": 0.0, "bill_conv_rate": None, "bills_pending": pending}


def _bill_totals(items: List[dict]) -> dict:
    """Consolidated bills ÷ walk-ins over tracked, uploaded periods."""
    settled = [i for i in items if not i.get("bills_pending") and i.get("groups", 0) > 0]
    g = sum(i["groups"] for i in settled)
    b = sum(i["bills"] for i in settled)
    return {
        "total_groups": sum(i.get("groups", 0) for i in items),
        "total_bills": b,
        "total_bill_amount": round(sum(i.get("bill_amount", 0) for i in items), 2),
        "untracked_bills": sum(i.get("bills_untracked", 0) for i in items),
        "bill_conv_rate": _conv(b, g),
        "pending_periods": sum(1 for i in items if i.get("bills_pending") and i.get("groups", 0) > 0),
    }


async def build_walkin_summary_for_pdf(date_from: str, date_to: str, branches: Optional[List[str]] = None) -> Optional[dict]:
    """pt.294 — store-wise "Walk-ins vs Bills" block for the Daily/period Sales Report PDF.
    Same maths as the Walk-in Tracker (bills ÷ walk-in groups). None when nothing was logged."""
    if not date_from or not date_to:
        return None
    date_q = {"$gte": date_from, "$lte": date_to}
    allowed = [normalize_branch(b) for b in branches] if branches else None
    match = build_branch_filter(allowed, None)
    cells = await _wi_bill_cells(date_q, allowed, None)
    if not any(c["groups"] > 0 for c in cells.values()):
        return None
    latest = await _latest_invoice_date()
    per_branch = _rollup(cells, lambda d, b: normalize_branch(b) or b, lambda d: (latest is None) or (d > latest))
    people: Dict[str, int] = {}
    peak: Dict[str, dict] = {}
    for r in await db.walk_in_live_entries.aggregate([
        {"$match": {**match, "date": date_q}},
        {"$group": {"_id": {"b": "$branch", "h": "$hour_slot"}, "people": {"$sum": {"$ifNull": ["$group_size", 1]}}, "groups": {"$sum": 1}}},
    ]).to_list(5000):
        b = normalize_branch(r["_id"]["b"]) or r["_id"]["b"]
        if (b or "").upper() in WALKIN_HO_NAMES:
            continue
        people[b] = people.get(b, 0) + int(r["people"])
        if r["groups"] > peak.get(b, {}).get("groups", 0):
            peak[b] = {"groups": r["groups"], "hour": r["_id"]["h"]}
    rows = []
    for b, it in per_branch.items():
        if it["groups"] <= 0 and it["bills"] <= 0 and it["bills_untracked"] <= 0:
            continue
        h = peak.get(b, {}).get("hour")
        rows.append({
            "branch": b, "footfall": people.get(b, 0), "groups": it["groups"], "bills": it["bills"],
            "bill_conv_rate": it["bill_conv_rate"], "bills_pending": it["bills_pending"],
            "no_bill": max(it["groups"] - it["bills"], 0) if not it["bills_pending"] else None,
            "untracked": it["bills_untracked"],
            "peak_hour": (f"{int(h) % 12 or 12}{'AM' if int(h) < 12 else 'PM'}" if h is not None and date_from == date_to else None),
        })
    rows.sort(key=lambda r: -r["groups"])
    tot = _bill_totals(list(per_branch.values()))
    return {
        "date_from": date_from, "date_to": date_to, "single_day": date_from == date_to, "rows": rows,
        "totals": {"footfall": sum(people.values()), **tot}, "latest_bill_date": latest,
    }


@router.get("/analytics/daily")
async def daily_analytics(
    employee_id: str = Query(...),
    date: str = Query(..., description="YYYY-MM-DD"),
    branch: Optional[str] = None,
):
    """Hourly breakdown for a specific date. Returns 24 hour slots."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = build_branch_filter(allowed, branch)
    match["date"] = date

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$hour_slot",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(24)

    # Fill all 24 hours
    hour_map = {r["_id"]: r for r in results}
    hourly = []
    total_walk_ins = 0
    total_conversions = 0
    peak_hour = 0
    peak_count = 0
    for h in range(24):
        data = hour_map.get(h, {})
        w = data.get("walk_ins", 0)
        c = data.get("conversions", 0)
        total_walk_ins += w
        total_conversions += c
        if w > peak_count:
            peak_count = w
            peak_hour = h
        hourly.append({
            "hour": h,
            "label": f"{h:02d}:00",
            "walk_ins": w,
            "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
        })

    # ── Per-employee breakdown & hourly groups from live entries ──
    live_match = {"date": date}
    if match.get("branch"):
        live_match["branch"] = match["branch"]

    emp_pipeline = [
        {"$match": live_match},
        {"$group": {
            "_id": {"emp_id": "$employee_id", "emp_name": "$employee_name"},
            "branch": {"$first": "$branch"},
            "groups": {"$sum": 1},
            "customers": {"$sum": "$group_size"},
            "purchase_groups": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, 1, 0]}},
            "purchase_customers": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, "$group_size", 0]}},
            "scheme_groups": {"$sum": {"$cond": [{"$eq": ["$category", "scheme"]}, 1, 0]}},
            "scheme_customers": {"$sum": {"$cond": [{"$eq": ["$category", "scheme"]}, "$group_size", 0]}},
        }},
        {"$sort": {"customers": -1}},
    ]
    emp_results = await db.walk_in_live_entries.aggregate(emp_pipeline).to_list(100)
    employees = [{
        "employee_id": e["_id"]["emp_id"],
        "employee_name": e["_id"]["emp_name"],
        "branch": e.get("branch"),
        "groups": e["groups"],
        "customers": e["customers"],
        "purchase_groups": e["purchase_groups"],
        "purchase_customers": e["purchase_customers"],
        "scheme_groups": e["scheme_groups"],
        "scheme_customers": e["scheme_customers"],
    } for e in emp_results]

    live_hour_pipeline = [
        {"$match": live_match},
        {"$group": {"_id": "$hour_slot", "groups": {"$sum": 1}, "customers": {"$sum": "$group_size"}}},
        {"$sort": {"_id": 1}},
    ]
    live_hour_results = await db.walk_in_live_entries.aggregate(live_hour_pipeline).to_list(24)
    live_hour_map = {r["_id"]: r for r in live_hour_results}
    hourly_groups = []
    for h in range(9, 23):
        data = live_hour_map.get(h)
        g = data["groups"] if data else 0
        c = data["customers"] if data else 0
        if h < 12:
            label = f"{h}-{h+1}"
        elif h == 12:
            label = "12-1"
        else:
            label = f"{h-12}-{h-11}"
        hourly_groups.append({"hour": h, "label": label, "groups": g, "customers": c})

    # ── Per-store breakdown (footfall + sales-target progress) ──
    # For the Daily tab: EVERY retail store the viewer can see (HO excluded),
    # showing that date's walk-ins/conversions and — for today — the sales-target
    # progress. Lets chairman/directors see "how many came" per store at a glance.
    uae_today = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%d")
    is_today = (date == uae_today)
    scope = [normalize_branch(branch)] if branch else allowed
    store_names = await list_retail_stores(scope)

    sb_match = {"date": date}
    if branch:
        sb_match["branch"] = normalize_branch(branch)
    elif allowed is not None:
        sb_match["branch"] = {"$in": allowed}
    wb = await db.walk_ins.aggregate([
        {"$match": sb_match},
        {"$group": {"_id": "$branch", "walk_ins": {"$sum": "$walk_in_count"},
                    "conversions": {"$sum": "$conversion_count"}}},
    ]).to_list(200)
    wbmap = {r["_id"]: r for r in wb}
    pb = await db.walk_in_live_entries.aggregate([
        {"$match": {"date": date, "category": "purchase"}},
        {"$group": {"_id": "$branch", "groups": {"$sum": 1}}},
    ]).to_list(200)
    pbmap = {r["_id"]: r["groups"] for r in pb}
    # Previous day's footfall per store → "vs yesterday" trend arrow.
    prev_date = (datetime.strptime(date, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    prev_match = dict(sb_match)
    prev_match["date"] = prev_date
    pw = await db.walk_ins.aggregate([
        {"$match": prev_match},
        {"$group": {"_id": "$branch", "walk_ins": {"$sum": "$walk_in_count"}}},
    ]).to_list(200)
    pwmap = {r["_id"]: r["walk_ins"] for r in pw}
    tdocs = await db.walk_in_targets.find({}, {"_id": 0}).to_list(100)
    tmap = {normalize_branch(t["branch"]): t.get("daily_target", 0) for t in tdocs
            if normalize_branch(t["branch"]) not in WALKIN_HO_NAMES}

    # pt.315 — Director Entry Log: who logged each store's walk-ins that day (keypad loggers from the live
    # entries + bulk / manual entries from the hourly rows that carry no live counts)
    kp = await db.walk_in_live_entries.aggregate([
        {"$match": {**({"branch": sb_match["branch"]} if "branch" in sb_match else {}), "date": date}},
        {"$group": {"_id": {"b": "$branch", "e": "$employee_id", "n": "$employee_name"}, "groups": {"$sum": 1}, "customers": {"$sum": "$group_size"}, "hours": {"$addToSet": "$hour_slot"}}},
        {"$sort": {"customers": -1}},
    ]).to_list(500)
    live_hours_by_store: dict = {}
    loggers_by_store: dict = {}
    for r in kp:
        b = r["_id"]["b"]
        live_hours_by_store.setdefault(b, set()).update(int(h) for h in r["hours"])
        loggers_by_store.setdefault(b, []).append({"employee_id": r["_id"]["e"], "name": r["_id"]["n"], "source": "keypad", "groups": r["groups"], "customers": r["customers"], "hours": len(r["hours"])})
    bulk_rows = await db.walk_ins.find({**sb_match, "entered_by": {"$nin": [None, ""]}}, {"_id": 0, "branch": 1, "hour_slot": 1, "walk_in_count": 1, "entered_by": 1, "source": 1, "updated_at": 1, "overwrote_live": 1}).to_list(2000)
    bulk_ids = {str(r["entered_by"]) for r in bulk_rows}
    bulk_names = {u["employee_id"]: u.get("name") async for u in db.users.find({"employee_id": {"$in": list(bulk_ids)}}, {"_id": 0, "employee_id": 1, "name": 1})} if bulk_ids else {}
    bulk_agg: dict = {}
    for r in bulk_rows:
        b = r["branch"]
        is_bulk = r.get("source") in ("bulk", "manual") or (r.get("source") is None and int(r.get("hour_slot", -1)) not in live_hours_by_store.get(b, set()))
        if not is_bulk:
            continue
        k = (b, str(r["entered_by"]))
        slot = bulk_agg.setdefault(k, {"employee_id": str(r["entered_by"]), "name": bulk_names.get(str(r["entered_by"])) or str(r["entered_by"]), "source": "bulk", "groups": 0, "customers": 0, "hours": 0, "overwrote_live": 0, "last_at": None})
        slot["hours"] += 1
        slot["customers"] += int(r.get("walk_in_count") or 0)
        slot["overwrote_live"] += 1 if r.get("overwrote_live") else 0
        slot["last_at"] = max(slot["last_at"] or "", str(r.get("updated_at") or ""))
    for (b, _), v in bulk_agg.items():
        loggers_by_store.setdefault(b, []).append(v)

    store_breakdown = []
    _op_roles_t = {"coo", "md", "chairman", "superadmin", "hr"}
    _mgmt_roles_t = {"manager", "hod", "director", "cluster_director", "zonal_director"}
    latest_bill = await _latest_invoice_date()
    bills_pending = (latest_bill is None) or (date > latest_bill)
    _cells = await _wi_bill_cells(date, allowed, branch)
    _by_store = _rollup(_cells, lambda d, b: b, lambda d: bills_pending)
    for bn in store_names:
        wrec = wbmap.get(bn, {})
        wi = wrec.get("walk_ins", 0)
        cv = wrec.get("conversions", 0)
        dt = tmap.get(bn, 0)
        cur = pbmap.get(bn, 0)
        prev = pwmap.get(bn, 0)
        trend_pct = round((wi - prev) / prev * 100) if prev > 0 else None
        # A user may set this store's walk-in target if they are operational (any
        # store) or a branch-manager/director responsible for it (mirrors the
        # POST /target permission check so the UI only offers editable stores).
        can_set = (role in _op_roles_t) or (
            role in _mgmt_roles_t and (allowed is None or bn in allowed)
        )
        store_breakdown.append({
            "branch": bn,
            "walk_ins": wi,
            "conversions": cv,
            "conversion_rate": round(cv / wi * 100, 1) if wi > 0 else 0,
            "daily_target": dt,
            "target_set": dt > 0,
            "current": cur,
            "percentage": round(cur / dt * 100, 1) if dt > 0 else 0,
            "prev_walk_ins": prev,
            "trend_pct": trend_pct,
            "can_set_target": can_set,
            "loggers": loggers_by_store.get(bn, []),  # pt.315 — who logged this store's walk-ins (keypad / bulk)
            "entry_sources": {"keypad": sum(1 for x in loggers_by_store.get(bn, []) if x["source"] == "keypad"), "bulk": sum(1 for x in loggers_by_store.get(bn, []) if x["source"] == "bulk")},
            **_bill_fields(_by_store.get(bn), bills_pending),
        })
    store_breakdown.sort(key=lambda x: (-x["walk_ins"], x["branch"]))
    _all_items = list(store_breakdown) + [
        _bill_fields(v, bills_pending) for b, v in _by_store.items() if b not in store_names and b not in WALKIN_HO_NAMES
    ]

    return {
        "date": date,
        "hourly": hourly,
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_hour": f"{peak_hour:02d}:00",
        "peak_count": peak_count,
        "employees": employees,
        "hourly_groups": hourly_groups,
        "store_breakdown": store_breakdown,
        "is_today": is_today,
        "bills_pending": bills_pending,
        "latest_bill_date": latest_bill,
        **_bill_totals(_all_items),
    }


@router.get("/analytics/weekly")
async def weekly_analytics(
    employee_id: str = Query(...),
    date: str = Query(..., description="Any date in the week (YYYY-MM-DD)"),
    branch: Optional[str] = None,
):
    """Day-wise breakdown for the week containing the given date."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    ref = datetime.strptime(date, "%Y-%m-%d")
    week_start = ref - timedelta(days=ref.weekday())  # Monday
    week_end = week_start + timedelta(days=6)  # Sunday
    start_str = week_start.strftime("%Y-%m-%d")
    end_str = week_end.strftime("%Y-%m-%d")

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": start_str, "$lte": end_str}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$date",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(7)
    day_map = {r["_id"]: r for r in results}

    days_of_week = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    daily = []
    total_walk_ins = 0
    total_conversions = 0
    peak_day = ""
    peak_count = 0
    latest_bill = await _latest_invoice_date()
    _pending = lambda ds: (latest_bill is None) or (ds > latest_bill)  # noqa: E731
    _by_day = _rollup(await _wi_bill_cells({"$gte": start_str, "$lte": end_str}, allowed, branch), lambda d, b: d, _pending)

    for i in range(7):
        d = week_start + timedelta(days=i)
        ds = d.strftime("%Y-%m-%d")
        data = day_map.get(ds, {})
        w = data.get("walk_ins", 0)
        c = data.get("conversions", 0)
        total_walk_ins += w
        total_conversions += c
        if w > peak_count:
            peak_count = w
            peak_day = days_of_week[i]
        daily.append({
            "date": ds,
            "day": days_of_week[i],
            "walk_ins": w,
            "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
            **_bill_fields(_by_day.get(ds), _pending(ds)),
        })

    return {
        "week_start": start_str,
        "week_end": end_str,
        "daily": daily,
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_day": peak_day,
        "peak_count": peak_count,
        "avg_daily": round(total_walk_ins / 7, 1),
        "latest_bill_date": latest_bill,
        **_bill_totals(daily),
    }


@router.get("/analytics/monthly")
async def monthly_analytics(
    employee_id: str = Query(...),
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: Optional[str] = None,
):
    """Daily breakdown for a specific month."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    start_str = f"{year}-{month:02d}-01"
    if month == 12:
        end_str = f"{year + 1}-01-01"
    else:
        end_str = f"{year}-{month + 1:02d}-01"

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": start_str, "$lt": end_str}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$date",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(31)

    total_walk_ins = sum(r["walk_ins"] for r in results)
    total_conversions = sum(r["conversions"] for r in results)
    peak = max(results, key=lambda r: r["walk_ins"]) if results else {"_id": "", "walk_ins": 0}
    active_days = len([r for r in results if r["walk_ins"] > 0])
    latest_bill = await _latest_invoice_date()
    _pending = lambda ds: (latest_bill is None) or (ds > latest_bill)  # noqa: E731
    _cells = await _wi_bill_cells({"$gte": start_str, "$lt": end_str}, allowed, branch)
    _by_day = _rollup(_cells, lambda d, b: d, _pending)
    _by_week = _rollup(_cells, lambda d, b: datetime.strptime(d, "%Y-%m-%d").isocalendar()[1], _pending)

    # Also compute week-wise summary
    weeks = {}
    for r in results:
        d = datetime.strptime(r["_id"], "%Y-%m-%d")
        week_num = d.isocalendar()[1]
        if week_num not in weeks:
            weeks[week_num] = {"walk_ins": 0, "conversions": 0, "label": f"Week {len(weeks) + 1}", **_bill_fields(_by_week.get(week_num), _pending(r["_id"]))}
        weeks[week_num]["walk_ins"] += r["walk_ins"]
        weeks[week_num]["conversions"] += r["conversions"]
    weekly_summary = list(weeks.values())
    daily = [{"date": r["_id"], "walk_ins": r["walk_ins"], "conversions": r["conversions"],
              "conversion_rate": round(r["conversions"] / r["walk_ins"] * 100, 1) if r["walk_ins"] > 0 else 0,
              **_bill_fields(_by_day.get(r["_id"]), _pending(r["_id"]))}
             for r in results]

    return {
        "year": year, "month": month,
        "daily": daily,
        "weekly_summary": weekly_summary,
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_date": peak["_id"],
        "peak_count": peak["walk_ins"],
        "avg_daily": round(total_walk_ins / active_days, 1) if active_days > 0 else 0,
        "active_days": active_days,
        "latest_bill_date": latest_bill,
        **_bill_totals(daily),
    }


@router.get("/analytics/yearly")
async def yearly_analytics(
    employee_id: str = Query(...),
    year: int = Query(...),
    branch: Optional[str] = None,
):
    """Month-wise breakdown for a specific year."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    start_str = f"{year}-01-01"
    end_str = f"{year + 1}-01-01"

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": start_str, "$lt": end_str}

    pipeline = [
        {"$match": match},
        {"$addFields": {"month_num": {"$toInt": {"$substr": ["$date", 5, 2]}}}},
        {"$group": {
            "_id": "$month_num",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(12)

    month_map = {r["_id"]: r for r in results}
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    monthly = []
    total_walk_ins = 0
    total_conversions = 0
    peak_month = ""
    peak_count = 0
    latest_bill = await _latest_invoice_date()
    _by_month = _rollup(await _wi_bill_cells({"$gte": start_str, "$lt": end_str}, allowed, branch),
                        lambda d, b: int(d[5:7]), lambda d: (latest_bill is None) or (d > latest_bill))

    for m in range(1, 13):
        data = month_map.get(m, {})
        w = data.get("walk_ins", 0)
        c = data.get("conversions", 0)
        total_walk_ins += w
        total_conversions += c
        if w > peak_count:
            peak_count = w
            peak_month = month_names[m - 1]
        monthly.append({
            "month": m, "label": month_names[m - 1],
            "walk_ins": w, "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
            **_bill_fields(_by_month.get(m), (latest_bill is None) or (f"{year}-{m:02d}" > latest_bill[:7])),
        })

    return {
        "year": year,
        "monthly": monthly,
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_month": peak_month,
        "peak_count": peak_count,
        "avg_monthly": round(total_walk_ins / 12, 1),
        "latest_bill_date": latest_bill,
        **_bill_totals(monthly),
    }


@router.get("/analytics/branch-comparison")
async def branch_comparison(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
):
    """Compare walk-in performance across branches for a date range."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = {"date": {"$gte": date_from, "$lte": date_to}}
    if allowed is not None:
        match["branch"] = {"$in": allowed}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$branch",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
            "days": {"$addToSet": "$date"},
        }},
        {"$addFields": {"active_days": {"$size": "$days"}}},
        {"$project": {"days": 0}},
        {"$sort": {"walk_ins": -1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(200)

    # Drop branches switched OFF in Branch Management (metadata.is_active=False)
    # so a paused store stops appearing in the Branches comparison tab.
    from routes.sales_dashboard.core import get_inactive_branch_aliases
    from helpers.branch_scope import normalize_branch as _nbr
    _inactive = {_nbr(b) for b in await get_inactive_branch_aliases()}
    results = [r for r in results if _nbr(r["_id"]) not in _inactive]

    # v213.164 — "vs yesterday" per branch: latest day in the range vs the day
    # before, so the Branches tab shows a footfall trend arrow per store.
    prev_day = (datetime.strptime(date_to, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    day_match = {"date": {"$in": [date_to, prev_day]}}
    if allowed is not None:
        day_match["branch"] = {"$in": allowed}
    day_rows = await db.walk_ins.aggregate([
        {"$match": day_match},
        {"$group": {"_id": {"branch": "$branch", "date": "$date"},
                    "walk_ins": {"$sum": "$walk_in_count"}}},
    ]).to_list(400)
    today_map, prev_map = {}, {}
    for r in day_rows:
        b = r["_id"]["branch"]
        if r["_id"]["date"] == date_to:
            today_map[b] = r["walk_ins"]
        else:
            prev_map[b] = r["walk_ins"]

    grand_total = sum(r["walk_ins"] for r in results)
    latest_bill = await _latest_invoice_date()
    _pending = (latest_bill is None) or (date_from > latest_bill)
    _by_branch = _rollup(await _wi_bill_cells({"$gte": date_from, "$lte": date_to}, allowed, None),
                         lambda d, b: b, lambda d: (latest_bill is None) or (d > latest_bill))
    branches = []
    for r in results:
        w = r["walk_ins"]
        c = r["conversions"]
        tw = today_map.get(r["_id"], 0)
        pw = prev_map.get(r["_id"], 0)
        trend_pct = round((tw - pw) / pw * 100) if pw > 0 else None
        branches.append({
            "branch": r["_id"],
            "walk_ins": w,
            "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
            "share_pct": round(w / grand_total * 100, 1) if grand_total > 0 else 0,
            "active_days": r["active_days"],
            "avg_daily": round(w / r["active_days"], 1) if r["active_days"] > 0 else 0,
            "today_walk_ins": tw,
            "prev_walk_ins": pw,
            "trend_pct": trend_pct,
            **_bill_fields(_by_branch.get(r["_id"]), _pending),
        })
    _all_items = list(branches) + [
        _bill_fields(v, _pending) for b, v in _by_branch.items()
        if b not in {x["branch"] for x in branches} and _nbr(b) not in _inactive and b not in WALKIN_HO_NAMES
    ]

    return {
        "date_from": date_from, "date_to": date_to,
        "latest_day": date_to, "prev_day": prev_day,
        "branches": branches,
        "grand_total": grand_total,
        "latest_bill_date": latest_bill,
        **_bill_totals(_all_items),
    }


@router.get("/analytics/peak-hours")
async def peak_hours_analysis(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
    branch: Optional[str] = None,
):
    """Analyze peak hours across a date range. Shows avg walk-ins per hour slot."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": date_from, "$lte": date_to}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$hour_slot",
            "total_walk_ins": {"$sum": "$walk_in_count"},
            "total_conversions": {"$sum": "$conversion_count"},
            "entry_count": {"$sum": 1},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(24)

    hour_map = {r["_id"]: r for r in results}
    hourly = []
    for h in range(24):
        data = hour_map.get(h, {})
        total = data.get("total_walk_ins", 0)
        count = data.get("entry_count", 1) or 1
        hourly.append({
            "hour": h,
            "label": f"{h:02d}:00",
            "avg_walk_ins": round(total / count, 1),
            "total_walk_ins": total,
        })

    sorted_by_avg = sorted(hourly, key=lambda x: x["avg_walk_ins"], reverse=True)
    top3 = sorted_by_avg[:3]

    return {
        "date_from": date_from, "date_to": date_to,
        "hourly": hourly,
        "top_peak_hours": [{"hour": t["label"], "avg": t["avg_walk_ins"]} for t in top3],
    }


@router.get("/branches")
async def get_walk_in_branches(employee_id: str = Query(...)):
    """Get list of branches that have walk-in data, filtered by user access."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = {}
    if allowed is not None:
        match["branch"] = {"$in": allowed}

    branches = await db.walk_ins.distinct("branch", match)
    # Also get all branches from the branches collection for entry form.
    # Head Office is NEVER a retail store — exclude it from the store picker.
    all_branches = await db.branches.find(
        {"status": {"$ne": "inactive"}}, {"_id": 0, "name": 1}
    ).to_list(200)
    all_branch_names = sorted({
        normalize_branch(b["name"]) for b in all_branches
        if b.get("name") and b["name"].strip().upper() not in ("HO", "HEAD OFFICE", "HEADOFFICE")
    })
    if allowed is not None and not is_full_access(employee_id, role):
        scoped = {normalize_branch(b) for b in allowed}
        all_branch_names = [b for b in all_branch_names if normalize_branch(b) in scoped] or all_branch_names

    return {"data_branches": sorted(branches), "all_branches": all_branch_names}


@router.get("/analytics/heatmap")
async def heatmap_analytics(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
    branch: Optional[str] = None,
):
    """
    Heatmap data: average walk-ins per hour-slot per day-of-week.
    Returns a 7x24 grid (days x hours) with intensity values.
    """
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": date_from, "$lte": date_to}

    pipeline = [
        {"$match": match},
        {"$addFields": {
            "parsed_date": {"$dateFromString": {"dateString": "$date", "format": "%Y-%m-%d"}},
        }},
        {"$addFields": {
            "day_of_week": {"$dayOfWeek": "$parsed_date"},  # 1=Sun, 2=Mon...7=Sat
        }},
        {"$group": {
            "_id": {"dow": "$day_of_week", "hour": "$hour_slot"},
            "total_walk_ins": {"$sum": "$walk_in_count"},
            "total_conversions": {"$sum": "$conversion_count"},
            "count": {"$sum": 1},
        }},
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(168)  # 7*24

    # Build the 7x24 grid
    day_names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    grid = []
    max_avg = 0
    all_cells = []

    for dow in range(1, 8):  # 1=Sun...7=Sat
        day_data = []
        for hour in range(24):
            match_item = next((r for r in results if r["_id"]["dow"] == dow and r["_id"]["hour"] == hour), None)
            if match_item:
                avg = round(match_item["total_walk_ins"] / match_item["count"], 1)
                conv_avg = round(match_item["total_conversions"] / match_item["count"], 1)
            else:
                avg = 0
                conv_avg = 0
            max_avg = max(max_avg, avg)
            cell = {"hour": hour, "avg_walk_ins": avg, "avg_conversions": conv_avg}
            day_data.append(cell)
            all_cells.append({"day": day_names[dow - 1], "hour": hour, "avg": avg, "conv_avg": conv_avg})
        grid.append({"day": day_names[dow - 1], "day_index": dow, "hours": day_data})

    # Find top 5 peak slots
    sorted_cells = sorted(all_cells, key=lambda c: c["avg"], reverse=True)
    top_peaks = sorted_cells[:5]

    # Find quietest slots (non-zero)
    non_zero = [c for c in sorted_cells if c["avg"] > 0]
    quietest = sorted(non_zero, key=lambda c: c["avg"])[:5] if non_zero else []

    return {
        "date_from": date_from, "date_to": date_to,
        "grid": grid,
        "max_avg": max_avg,
        "top_peaks": [{"day": p["day"], "hour": f"{p['hour']:02d}:00", "avg": p["avg"]} for p in top_peaks],
        "quietest": [{"day": q["day"], "hour": f"{q['hour']:02d}:00", "avg": q["avg"]} for q in quietest],
    }


@router.get("/analytics/ai-insights")
async def ai_insights(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
    branch: Optional[str] = None,
    force: bool = Query(False, description="Bypass cache and re-run the AI analysis"),
):
    """
    AI-powered staffing insights based on walk-in patterns.
    Uses LLM to analyze heatmap data and generate actionable recommendations.
    """
    from dotenv import load_dotenv
    load_dotenv()

    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    # Gather heatmap data
    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": date_from, "$lte": date_to}

    pipeline = [
        {"$match": match},
        {"$addFields": {
            "parsed_date": {"$dateFromString": {"dateString": "$date", "format": "%Y-%m-%d"}},
        }},
        {"$addFields": {
            "day_of_week": {"$dayOfWeek": "$parsed_date"},
        }},
        {"$group": {
            "_id": {"dow": "$day_of_week", "hour": "$hour_slot"},
            "total_walk_ins": {"$sum": "$walk_in_count"},
            "total_conversions": {"$sum": "$conversion_count"},
            "count": {"$sum": 1},
        }},
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(168)

    if not results:
        return {"insights": [], "summary": "No walk-in data available for analysis."}

    # Build readable data summary for the LLM
    day_names = {1: "Sunday", 2: "Monday", 3: "Tuesday", 4: "Wednesday", 5: "Thursday", 6: "Friday", 7: "Saturday"}
    data_lines = []
    for r in sorted(results, key=lambda x: (x["_id"]["dow"], x["_id"]["hour"])):
        dow = r["_id"]["dow"]
        hour = r["_id"]["hour"]
        avg_walk = round(r["total_walk_ins"] / r["count"], 1)
        avg_conv = round(r["total_conversions"] / r["count"], 1)
        conv_rate = round(avg_conv / avg_walk * 100, 1) if avg_walk > 0 else 0
        data_lines.append(f"{day_names[dow]} {hour:02d}:00 - Avg Walk-Ins: {avg_walk}, Avg Conversions: {avg_conv}, Conv Rate: {conv_rate}%")

    # Also get branch totals
    branch_pipeline = [
        {"$match": {"date": {"$gte": date_from, "$lte": date_to}} | ({"branch": {"$in": allowed}} if allowed else {})},
        {"$group": {"_id": "$branch", "total": {"$sum": "$walk_in_count"}, "conversions": {"$sum": "$conversion_count"}}},
        {"$sort": {"total": -1}},
    ]
    branch_data = await db.walk_ins.aggregate(branch_pipeline).to_list(50)
    branch_summary = ", ".join([f"{b['_id']}: {b['total']} walk-ins ({round(b['conversions']/b['total']*100,1) if b['total']>0 else 0}% conversion)" for b in branch_data])

    branch_context = f"for branch {branch}" if branch else f"across branches: {branch_summary}"
    data_summary = "\n".join(data_lines)

    # pt.107 — cache the (expensive) LLM analysis so re-opening the Insights tab
    # is INSTANT and doesn't re-run GPT every time. Re-generates only when the
    # underlying walk-in data changes (hash mismatch) or the caller taps Refresh
    # (force=true). This fixes the "insights keep re-analyzing when I read them".
    import hashlib
    _scope_sig = branch or (",".join(sorted(allowed)) if allowed else "ALL")
    _cache_key = f"{_scope_sig}|{date_from}|{date_to}"
    _data_hash = hashlib.md5((data_summary + "||" + branch_summary).encode("utf-8")).hexdigest()
    if not force:
        _cached = await db.walk_in_ai_cache.find_one({"_id": _cache_key})
        if _cached and _cached.get("data_hash") == _data_hash and _cached.get("payload"):
            _p = dict(_cached["payload"])
            _p["cached"] = True
            return _p

    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        api_key = os.environ.get("EMERGENT_LLM_KEY", "")

        chat = LlmChat(
            api_key=api_key,
            session_id=f"walk-in-insights-{employee_id}-{date_from}",
            system_message="""You are an expert retail operations analyst for Nishka Jewellery stores in the UAE. 
You analyze walk-in foot traffic data and provide actionable staffing and operational recommendations.
Your tone is professional but practical. Give specific, numbered recommendations.
Focus on: peak staffing, break scheduling, conversion optimization, and operational efficiency.
Keep responses concise - max 6 recommendations. Each should be 1-2 sentences with specific times and days."""
        ).with_model("openai", "gpt-5.2")

        prompt = f"""Analyze this walk-in foot traffic data {branch_context} for the period {date_from} to {date_to}:

{data_summary}

Based on this data, provide:
1. PEAK HOURS ANALYSIS: When are the busiest times? Which days and hours have the highest traffic?
2. STAFFING RECOMMENDATIONS: When should we increase staff? When can we reduce?
3. BREAK SCHEDULING: When should staff NOT take breaks? What are the optimal break windows?
4. CONVERSION INSIGHTS: Which time slots have low conversion rates that need attention?
5. OPERATIONAL TIPS: Any patterns that suggest specific actions (e.g., weekend vs weekday differences)?

Format each recommendation as a JSON array of objects with keys: "category" (one of: STAFFING, BREAKS, CONVERSION, PATTERN, ACTION), "priority" (HIGH/MEDIUM/LOW), "recommendation" (the actionable insight), "time_context" (specific days/hours involved).
Return ONLY the JSON array, no other text."""

        user_msg = UserMessage(text=prompt)
        response = await chat.send_message(user_msg)

        # Parse the LLM response
        import json
        try:
            # Try to extract JSON from the response
            response_text = response.strip()
            if response_text.startswith("```"):
                response_text = response_text.split("```")[1]
                if response_text.startswith("json"):
                    response_text = response_text[4:]
            insights = json.loads(response_text)
        except json.JSONDecodeError:
            # If JSON parsing fails, return as raw text
            insights = [{"category": "ANALYSIS", "priority": "HIGH", "recommendation": response, "time_context": fmt_range(date_from, date_to)}]

        payload = {
            "insights": insights,
            "branch": branch or "All Branches",
            "period": fmt_range(date_from, date_to),
            "data_points": len(results),
        }
        try:
            await db.walk_in_ai_cache.update_one(
                {"_id": _cache_key},
                {"$set": {"data_hash": _data_hash, "payload": payload, "updated_at": datetime.now(timezone.utc).isoformat()}},
                upsert=True,
            )
        except Exception:
            pass
        return payload

    except Exception as e:
        logger.error(f"AI insights error: {e}")
        # Fallback: Generate basic rule-based insights
        sorted_by_walk = sorted(results, key=lambda x: x["total_walk_ins"] / x["count"], reverse=True)
        top3 = sorted_by_walk[:3]
        bottom3 = sorted([r for r in results if r["total_walk_ins"] > 0], key=lambda x: x["total_walk_ins"] / x["count"])[:3]

        insights = []
        for r in top3:
            day = day_names[r["_id"]["dow"]]
            hour = r["_id"]["hour"]
            avg = round(r["total_walk_ins"] / r["count"], 1)
            insights.append({
                "category": "STAFFING",
                "priority": "HIGH",
                "recommendation": f"Ensure maximum staff coverage on {day}s at {hour:02d}:00 (avg {avg} walk-ins). Do not schedule breaks during this time.",
                "time_context": f"{day} {hour:02d}:00"
            })
        for r in bottom3:
            day = day_names[r["_id"]["dow"]]
            hour = r["_id"]["hour"]
            avg = round(r["total_walk_ins"] / r["count"], 1)
            insights.append({
                "category": "BREAKS",
                "priority": "MEDIUM",
                "recommendation": f"{day}s at {hour:02d}:00 is a low-traffic window (avg {avg} walk-ins). This is an ideal time for staff breaks or restocking.",
                "time_context": f"{day} {hour:02d}:00"
            })

        return {
            "insights": insights,
            "branch": branch or "All Branches",
            "period": fmt_range(date_from, date_to),
            "data_points": len(results),
            "ai_powered": False,
            "note": "Rule-based insights (AI unavailable)"
        }



# ── Walk-Outs (Lost-Sale capture) ───────────────────────────────
# A customer who walked in but left WITHOUT buying. Logged by store staff so
# managers/directors can follow up and recover the sale. Sits as its own tab
# between "Entry" and "Daily" in the Walk-Ins module.

WALK_OUT_STATUSES = ["Pending", "Contacted", "Converted", "Lost"]
_WALKOUT_MGMT_ROLES = {"manager", "hod", "director", "cluster_director",
                       "zonal_director", "hr", "coo", "md", "chairman", "superadmin"}


class WalkOutCreate(BaseModel):
    customer_name: str
    mobile: Optional[str] = ""
    item_type: str  # type of item the customer was looking for
    description: Optional[str] = ""  # size / design notes
    salesperson_id: Optional[str] = ""  # employee who attended
    senior_manager_informed: bool = False
    director_informed: bool = False
    follow_up_status: str = "Pending"
    branch: Optional[str] = None  # for multi-branch users; else from profile


class WalkOutUpdate(BaseModel):
    customer_name: Optional[str] = None
    mobile: Optional[str] = None
    item_type: Optional[str] = None
    description: Optional[str] = None
    salesperson_id: Optional[str] = None
    senior_manager_informed: Optional[bool] = None
    director_informed: Optional[bool] = None
    follow_up_status: Optional[str] = None


async def _name_for(employee_id: Optional[str]) -> str:
    if not employee_id:
        return ""
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    return (u or {}).get("name") or employee_id


def _serialize_walk_out(doc: dict, names: dict) -> dict:
    return {
        "id": doc.get("id"),
        "customer_name": doc.get("customer_name", ""),
        "mobile": doc.get("mobile", ""),
        "item_type": doc.get("item_type", ""),
        "description": doc.get("description", ""),
        "salesperson_id": doc.get("salesperson_id", ""),
        "salesperson_name": names.get(doc.get("salesperson_id", ""), doc.get("salesperson_id", "")),
        "senior_manager_informed": bool(doc.get("senior_manager_informed")),
        "director_informed": bool(doc.get("director_informed")),
        "follow_up_status": doc.get("follow_up_status", "Pending"),
        "branch": doc.get("branch", ""),
        "date": doc.get("date", ""),
        "created_by": doc.get("created_by", ""),
        "created_by_name": names.get(doc.get("created_by", ""), doc.get("created_by", "")),
        "created_at": doc.get("created_at", ""),
        "updated_at": doc.get("updated_at", ""),
    }


@router.post("/walk-outs", status_code=201)
async def create_walk_out(body: WalkOutCreate, employee_id: str = Query(...)):
    """Log a lost-sale (walk-out). Any store staff or manager can add for their
    own store; multi-branch users must pass `branch`."""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "branch_id": 1, "name": 1},
    )
    if not user:
        raise HTTPException(404, "User not found")

    role, allowed = await get_user_branches(employee_id)
    full = is_full_access(employee_id)

    # Resolve target branch
    if body.branch:
        branch = normalize_branch(body.branch)
        if not full and allowed is not None and branch not in allowed:
            raise HTTPException(403, "Not authorized for this branch")
    else:
        branch = normalize_branch(user.get("branch_id") or "")
    if not branch or branch in WALKIN_HO_NAMES:
        raise HTTPException(400, "A valid retail branch is required")

    status = body.follow_up_status if body.follow_up_status in WALK_OUT_STATUSES else "Pending"
    now = datetime.now(timezone.utc)
    uae_today = (now + timedelta(hours=4)).strftime("%Y-%m-%d")
    import uuid
    doc = {
        "id": uuid.uuid4().hex,
        "customer_name": (body.customer_name or "").strip(),
        "mobile": (body.mobile or "").strip(),
        "item_type": (body.item_type or "").strip(),
        "description": (body.description or "").strip(),
        "salesperson_id": (body.salesperson_id or "").strip(),
        "senior_manager_informed": bool(body.senior_manager_informed),
        "director_informed": bool(body.director_informed),
        "follow_up_status": status,
        "branch": branch,
        "date": uae_today,
        "created_by": employee_id,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    if not doc["customer_name"]:
        raise HTTPException(400, "Customer name is required")
    if not doc["item_type"]:
        raise HTTPException(400, "Type of item is required")
    await db.walk_outs.insert_one(dict(doc))
    names = {
        doc["salesperson_id"]: await _name_for(doc["salesperson_id"]),
        employee_id: user.get("name") or employee_id,
    }
    return {"message": "Walk-out logged", "walk_out": _serialize_walk_out(doc, names)}


@router.get("/walk-outs")
async def list_walk_outs(
    employee_id: str = Query(...),
    date: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch: Optional[str] = None,
    status: Optional[str] = None,
):
    """List walk-outs scoped to the caller: basic staff see only their own
    entries, managers their branch, directors their directed branches, admins
    all. Default returns the most recent 500."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not user:
        raise HTTPException(404, "User not found")
    role, allowed = await get_user_branches(employee_id)
    full = is_full_access(employee_id)

    q: dict = {}
    # Branch scope
    if branch:
        canon = normalize_branch(branch)
        if not full and allowed is not None and canon not in allowed:
            raise HTTPException(403, "Not authorized for this branch")
        q["branch"] = canon
    elif allowed is not None:
        q["branch"] = {"$in": allowed}

    # Basic staff (non-management, no full access) see ONLY their own entries
    if not full and role not in _WALKOUT_MGMT_ROLES:
        q["created_by"] = employee_id

    if date:
        q["date"] = date
    elif date_from or date_to:
        rng: dict = {}
        if date_from:
            rng["$gte"] = date_from
        if date_to:
            rng["$lte"] = date_to
        q["date"] = rng
    if status and status in WALK_OUT_STATUSES:
        q["follow_up_status"] = status

    docs = await db.walk_outs.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    ids = {d.get("salesperson_id") for d in docs} | {d.get("created_by") for d in docs}
    ids = {i for i in ids if i}
    name_docs = await db.users.find(
        {"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1}
    ).to_list(1000) if ids else []
    names = {d["employee_id"]: d.get("name") or d["employee_id"] for d in name_docs}

    items = [_serialize_walk_out(d, names) for d in docs]
    # Status breakdown for the in-app summary chips
    counts = {s: 0 for s in WALK_OUT_STATUSES}
    for it in items:
        counts[it["follow_up_status"]] = counts.get(it["follow_up_status"], 0) + 1
    return {"walk_outs": items, "total": len(items), "status_counts": counts,
            "statuses": WALK_OUT_STATUSES}


async def _can_manage_walk_out(employee_id: str, doc: dict) -> bool:
    """Edit/delete allowed for the creator, a manager/director with access to
    the entry's branch, or a full-access owner."""
    if is_full_access(employee_id):
        return True
    if doc.get("created_by") == employee_id:
        return True
    role, allowed = await get_user_branches(employee_id)
    if role in _WALKOUT_MGMT_ROLES and (allowed is None or doc.get("branch") in allowed):
        return True
    return False


@router.put("/walk-outs/{walk_out_id}")
async def update_walk_out(walk_out_id: str, body: WalkOutUpdate, employee_id: str = Query(...)):
    """Update a walk-out (e.g. advance the follow-up status). Creator or their
    managers only."""
    doc = await db.walk_outs.find_one({"id": walk_out_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Walk-out not found")
    if not await _can_manage_walk_out(employee_id, doc):
        raise HTTPException(403, "Not authorized to edit this walk-out")

    update: dict = {}
    for field in ("customer_name", "mobile", "item_type", "description", "salesperson_id"):
        val = getattr(body, field)
        if val is not None:
            update[field] = val.strip()
    for field in ("senior_manager_informed", "director_informed"):
        val = getattr(body, field)
        if val is not None:
            update[field] = bool(val)
    if body.follow_up_status is not None:
        if body.follow_up_status not in WALK_OUT_STATUSES:
            raise HTTPException(400, "Invalid follow-up status")
        update["follow_up_status"] = body.follow_up_status
    if not update:
        return {"message": "Nothing to update", "walk_out": _serialize_walk_out(doc, {})}
    update["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.walk_outs.update_one({"id": walk_out_id}, {"$set": update})
    merged = {**doc, **update}
    ids = {i for i in (merged.get("salesperson_id"), merged.get("created_by")) if i}
    name_docs = await db.users.find(
        {"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1}
    ).to_list(50) if ids else []
    names = {d["employee_id"]: d.get("name") or d["employee_id"] for d in name_docs}
    return {"message": "Walk-out updated", "walk_out": _serialize_walk_out(merged, names)}


@router.delete("/walk-outs/{walk_out_id}")
async def delete_walk_out(walk_out_id: str, employee_id: str = Query(...)):
    """Delete a walk-out. Creator or their managers only."""
    doc = await db.walk_outs.find_one({"id": walk_out_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Walk-out not found")
    if not await _can_manage_walk_out(employee_id, doc):
        raise HTTPException(403, "Not authorized to delete this walk-out")
    await db.walk_outs.delete_one({"id": walk_out_id})
    return {"message": "Walk-out deleted", "id": walk_out_id}


@router.get("/walk-outs/staff")
async def walk_out_staff(employee_id: str = Query(...), branch: Optional[str] = None):
    """Salesperson dropdown for the walk-out form — active staff of the relevant
    branch (the caller's store, or a chosen branch for multi-branch users)."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "branch_id": 1})
    if not user:
        raise HTTPException(404, "User not found")
    br = normalize_branch(branch or user.get("branch_id") or "")
    if not br or br in WALKIN_HO_NAMES:
        return {"branch": "", "staff": []}
    docs = [d async for d in db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1})
            if normalize_branch(d.get("branch_id")) == br]
    docs.sort(key=lambda d: d.get("name") or "")
    return {"branch": br, "staff": [
        {"employee_id": d["employee_id"], "name": d.get("name") or d["employee_id"], "role": d.get("role", "")}
        for d in docs
    ]}
