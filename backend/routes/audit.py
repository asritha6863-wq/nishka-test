from fastapi import APIRouter, HTTPException, UploadFile, File, Request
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

router = APIRouter(prefix="/api", tags=["Audit"])

@router.post("/audit-log")
async def create_audit_log(request: Request):
    """Frontend sends audit events with location"""
    data = await request.json()
    await log_audit(
        employee_id=data.get("employee_id", ""),
        action=data.get("action", ""),
        details=data.get("details", ""),
        latitude=data.get("latitude"),
        longitude=data.get("longitude"),
        ip_address=request.client.host if request.client else "",
    )
    return {"success": True}

@router.get("/audit-log")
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
        employee_id=data.get("employee_id", "unknown"),
        action="screenshot_attempt",
        details=data.get("details", "User attempted to capture screen"),
        ip_address=real_ip,
    )
    return {"success": True}

@router.get("/audit-log/login-report")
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
