from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.audit import log_audit
from helpers.session_auth import actor_id, require_admin

router = APIRouter(prefix="/api", tags=["Audit"])

# Sign-in, lockout, password and admin events are written by the server only (they feed the lockout counter and the security reports).
_SERVER_ONLY_ACTIONS = ("login", "account", "password", "admin", "emergency", "unlock", "lock", "portal_access", "permission",
                        "session", "security", "identity", "impersonat", "role", "otp", "device", "default_password")


async def _audit_admin(request: Request) -> None:
    await require_admin(request, "audit-log", "login-audit", "admin-management")


@router.post("/audit-log")
async def create_audit_log(request: Request):
    """Frontend sends audit events with location — always as the signed-in person."""
    data = await request.json()
    action = str(data.get("action") or "").strip().lower()[:60]
    if not action or action.startswith(_SERVER_ONLY_ACTIONS):
        raise HTTPException(status_code=403, detail="This event is recorded by the server itself")
    await log_audit(
        employee_id=actor_id(request),
        action=action,
        details=str(data.get("details") or "")[:500],
        latitude=data.get("latitude"),
        longitude=data.get("longitude"),
        ip_address=request.client.host if request.client else "",
    )
    return {"success": True}

@router.get("/audit-log", dependencies=[Depends(_audit_admin)])
async def get_audit_log(employee_id: str = None, action: str = None, limit: int = 100):
    """Retrieve audit logs for admin review"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if action:
        query["action"] = action
    logs = await db.audit_log.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    return logs

@router.post("/audit-log/screenshot-attempt")
async def report_screenshot_attempt(request: Request):
    """Log when a user attempts to take a screenshot (reported from mobile app)"""
    data = await request.json()
    real_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    await log_audit(
        employee_id=actor_id(request) or "unknown",
        action="screenshot_attempt",
        details=str(data.get("details") or "User attempted to capture screen")[:500],
        ip_address=real_ip,
    )
    return {"success": True}

@router.get("/audit-log/login-report", dependencies=[Depends(_audit_admin)])
async def get_login_report(days: int = 30):
    """Get aggregated login report for the admin portal"""
    from_date = datetime.utcnow() - timedelta(days=days)
    logs = await db.audit_log.find(
        {"action": {"$in": ["login", "login_failed"]}, "timestamp": {"$gte": from_date}},
        {"_id": 0}
    ).sort("timestamp", -1).to_list(5000)
    
    # Aggregate per employee
    employee_stats = {}
    for log in logs:
        eid = log.get("employee_id", "unknown")
        if eid not in employee_stats:
            employee_stats[eid] = {"logins": 0, "failed": 0, "last_login": None, "ips": set(), "last_city": "", "last_country": ""}
        if log["action"] == "login":
            employee_stats[eid]["logins"] += 1
            if not employee_stats[eid]["last_login"]:
                employee_stats[eid]["last_login"] = log.get("timestamp")
                employee_stats[eid]["last_city"] = log.get("city", "")
                employee_stats[eid]["last_country"] = log.get("country", "")
        else:
            employee_stats[eid]["failed"] += 1
        if log.get("ip_address"):
            employee_stats[eid]["ips"].add(log["ip_address"])
    
    # Convert sets to lists for JSON
    for eid in employee_stats:
        employee_stats[eid]["ips"] = list(employee_stats[eid]["ips"])
        if employee_stats[eid]["last_login"]:
            employee_stats[eid]["last_login"] = str(employee_stats[eid]["last_login"])
    
    # Get screenshot attempts
    screenshots = await db.audit_log.find(
        {"action": "screenshot_attempt", "timestamp": {"$gte": from_date}},
        {"_id": 0}
    ).sort("timestamp", -1).to_list(500)
    
    return {
        "period_days": days,
        "total_logins": sum(s["logins"] for s in employee_stats.values()),
        "total_failed": sum(s["failed"] for s in employee_stats.values()),
        "total_screenshot_attempts": len(screenshots),
        "employee_stats": employee_stats,
        "recent_logs": logs[:50],
        "screenshot_attempts": screenshots[:50],
    }

@router.get("/security-alerts")
async def get_security_alerts(threshold: int = 5, hours: int = 24):
    """Get security alerts: users with failed login attempts >= threshold in the last N hours"""
    from_time = datetime.utcnow() - timedelta(hours=hours)
    
    # Get failed logins in the time window
    failed_logs = await db.audit_log.find(
        {"action": "login_failed", "timestamp": {"$gte": from_time}},
        {"_id": 0}
    ).sort("timestamp", -1).to_list(5000)
    
    # Aggregate by employee_id
    user_fails = {}
    for log in failed_logs:
        eid = log.get("employee_id", "unknown")
        if eid not in user_fails:
            user_fails[eid] = {"count": 0, "ips": set(), "last_attempt": None, "last_city": "", "last_country": ""}
        user_fails[eid]["count"] += 1
        if log.get("ip_address"):
            user_fails[eid]["ips"].add(log["ip_address"])
        if not user_fails[eid]["last_attempt"]:
            user_fails[eid]["last_attempt"] = str(log.get("timestamp", ""))
            user_fails[eid]["last_city"] = log.get("city", "")
            user_fails[eid]["last_country"] = log.get("country", "")
    
    # Filter to threshold
    alerts = []
    for eid, data in user_fails.items():
        if data["count"] >= threshold:
            # Check if user exists
            user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "role": 1, "is_active": 1})
            alerts.append({
                "employee_id": eid,
                "name": user.get("name", "Unknown") if user else "Unknown User",
                "role": user.get("role", "unknown") if user else "unknown",
                "is_active": user.get("is_active", True) if user else None,
                "user_exists": user is not None,
                "failed_attempts": data["count"],
                "unique_ips": list(data["ips"]),
                "last_attempt": data["last_attempt"],
                "last_city": data["last_city"],
                "last_country": data["last_country"],
                "severity": "critical" if data["count"] >= 10 else "high" if data["count"] >= threshold else "medium"
            })
    
    alerts.sort(key=lambda x: x["failed_attempts"], reverse=True)
    
    return {
        "period_hours": hours,
        "threshold": threshold,
        "total_alerts": len(alerts),
        "total_failed_attempts": sum(a["failed_attempts"] for a in alerts),
        "alerts": alerts
    }

