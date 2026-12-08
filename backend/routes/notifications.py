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
from helpers.notifications import create_notification as helper_create_notification, create_bulk_notifications
from helpers.audit import log_audit
from helpers.session_auth import actor_id, actor_rank, current_actor, require_admin, require_self
from routes.settings import DEFAULT_SLA_SETTINGS
from routes.tickets import TICKET_DEPARTMENT_ROUTING

router = APIRouter(prefix="/api", tags=["Notifications"])


async def _notif_admin(request: Request) -> None:
    """Sending as the company and the read reports belong to the admin portal's notification pages."""
    await require_admin(request, "notification-center", "notification-report", "helpdesk-settings")


def _mine(request: Request) -> dict:
    """Your own notifications only (HR / admins: anyone's)."""
    actor = current_actor(request)
    if actor_rank(actor) >= 999:
        return {}
    me = str(actor.get("employee_id") or "")
    return {"$or": [{"recipient_employee_id": me}, {"recipient_id": me}]}


@router.get("/notifications/{employee_id}")
async def get_employee_notifications(employee_id: str, request: Request, limit: int = 100, unread_only: bool = False):
    """Get notifications for a specific employee (max 100)"""
    require_self(request, employee_id)
    if limit > 100:
        limit = 100
    # Support both field names for backward compatibility
    query = {"$or": [{"recipient_employee_id": employee_id}, {"recipient_id": employee_id}]}
    if unread_only:
        query["is_read"] = False
    
    notifications = await db.notifications.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    try:   # pt.626 — Approve / Reject straight from the list
        from routes.ticket_approver_alerts import bell_actions
        await bell_actions(notifications, employee_id)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("[notifications] ticket actions failed: %s", e)
    
    # Get unread count
    unread_count = await db.notifications.count_documents({
        "$or": [{"recipient_employee_id": employee_id}, {"recipient_id": employee_id}],
        "is_read": False
    })
    
    return {
        "notifications": notifications,
        "unread_count": unread_count
    }

@router.post("/notifications/{notification_id}/read")
async def mark_single_notification_read(notification_id: str, request: Request):
    """Mark a notification as read"""
    result = await db.notifications.update_one(
        {"notification_id": notification_id, **_mine(request)},
        {"$set": {"is_read": True, "read_at": datetime.utcnow()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Notification marked as read"}

@router.post("/notifications/{employee_id}/read-all")
async def mark_all_employee_notifications_read(employee_id: str, request: Request):
    """Mark all notifications as read for an employee"""
    require_self(request, employee_id)
    result = await db.notifications.update_many(
        {"$or": [{"recipient_employee_id": employee_id}, {"recipient_id": employee_id}], "is_read": False},
        {"$set": {"is_read": True, "read_at": datetime.utcnow()}}
    )
    return {"message": f"Marked {result.modified_count} notifications as read"}

@router.delete("/notifications/{notification_id}")
async def delete_single_notification(notification_id: str, request: Request):
    """Delete a notification"""
    result = await db.notifications.delete_one({"notification_id": notification_id, **_mine(request)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Notification deleted"}

# Branch Routes

# ============ Notifications System ============

class NotificationCreate(BaseModel):
    recipient_id: str  # employee_id of the recipient
    title: str
    message: str
    type: str  # sla_breach, escalation, ticket_update, approval_required, etc.
    reference_type: Optional[str] = None  # ticket, form, response, etc.
    reference_id: Optional[str] = None
    priority: str = "normal"  # low, normal, high, urgent

@router.post("/notifications", dependencies=[Depends(_notif_admin)])
async def create_notification(notification: NotificationCreate):
    """Create a new notification"""
    doc = {
        "notification_id": str(uuid.uuid4()),
        "recipient_employee_id": notification.recipient_id,
        "title": notification.title,
        "message": notification.message,
        "type": notification.type,
        "reference_type": notification.reference_type,
        "reference_id": notification.reference_id,
        "priority": notification.priority,
        "is_read": False,
        "created_at": datetime.utcnow()
    }
    await db.notifications.insert_one(doc)
    doc.pop("_id", None)
    try:  # pt.425 — phone alert too
        from helpers.push import kick_push
        kick_push([notification.recipient_id], notification.title, notification.message, notification.reference_type, notification.reference_id, notification.type or "")
    except Exception:  # noqa: BLE001
        pass
    return doc

@router.post("/notifications/run-sla-check", dependencies=[Depends(_notif_admin)])
async def run_sla_check_job():
    """
    Background job to check for SLA breaches and escalations.
    This should be called periodically (e.g., every hour via cron or scheduler).
    """
    now = datetime.utcnow()
    notifications_created = 0
    
    # Get SLA settings
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS
    
    if not sla_config.get("escalation_enabled", True):
        return {"message": "Escalation is disabled", "notifications_created": 0}
    
    director_days = sla_config.get("auto_escalate_to_director_days", 3)
    coo_days = sla_config.get("auto_escalate_to_coo_days", 7)
    notify_on_breach = sla_config.get("notify_on_sla_breach", True)
    notify_on_escalation = sla_config.get("notify_on_escalation", True)
    
    # Find all open tickets
    tickets = await db.tickets.find({
        "status": {"$nin": ["closed", "resolved", "rejected"]}
    }).to_list(1000)
    
    for ticket in tickets:
        created_at = ticket.get("created_at")
        ticket_id = ticket.get("ticket_id")
        if not created_at or not ticket_id:
            continue
        
        # Check if we already sent notification for this ticket today
        existing_notification = await db.notifications.find_one({
            "reference_id": ticket_id,
            "created_at": {"$gte": now - timedelta(hours=24)}
        })
        if existing_notification:
            continue
        
        priority = ticket.get("priority", "medium")
        priority_config = sla_config["priorities"].get(priority, {"resolution_hours": 24})
        sla_hours = priority_config.get("resolution_hours", 24)
        
        # Calculate SLA deadline
        sla_deadline = created_at + timedelta(hours=sla_hours)
        days_open = (now - created_at).days
        
        # Check for SLA breach
        if now > sla_deadline and notify_on_breach:
            hours_overdue = (now - sla_deadline).total_seconds() / 3600
            
            # Notify the assigned person
            assigned_to = ticket.get("assigned_to")
            if assigned_to:
                await db.notifications.insert_one({
                    "notification_id": str(uuid.uuid4()),
                    "recipient_id": assigned_to,
                    "title": "SLA Breach Alert",
                    "message": f"Ticket #{ticket_id} has breached SLA by {round(hours_overdue, 1)} hours. Priority: {priority.upper()}",
                    "type": "sla_breach",
                    "reference_type": "ticket",
                    "reference_id": ticket_id,
                    "priority": "urgent" if priority == "critical" else "high",
                    "is_read": False,
                    "created_at": now
                })
                notifications_created += 1
        
        # Check for escalation to Director
        if days_open >= director_days and days_open < coo_days and notify_on_escalation:
            # Get the department based on ticket category
            category = ticket.get("category", "")
            routing = TICKET_DEPARTMENT_ROUTING.get(category, "General Support")
            store_name = ticket.get("store_name", "Unknown Store")
            
            # Map category to department head role
            # Each department has a specific head/manager
            department_head_mapping = {
                "it_hardware": ["it_manager", "it_director"],  # IT tickets → IT Manager/Director
                "operations": ["operations_manager", "hod"],    # Operations → Ops Manager/HOD
                "maintenance": ["maintenance_manager", "hod"],  # Maintenance → Maintenance Manager
                "inventory": ["inventory_manager", "hod"],      # Inventory → Inventory Manager
                "hr_admin": ["hr", "hr_manager"],               # HR tickets → HR Manager
                "finance": ["finance_manager", "cfo"],          # Finance → Finance Manager/CFO
                "marketing": ["marketing_manager", "hod"],      # Marketing → Marketing Manager
                "investment": ["investment_manager", "hod"],    # Investment → Investment Manager
                "general": ["hod", "manager"],                  # General → HOD/Manager
            }
            
            target_roles = department_head_mapping.get(category, ["hod", "manager"])
            
            # Find the department head for this category (skip resigned staff)
            dept_heads = await db.users.find({
                "role": {"$in": target_roles}, "is_active": {"$ne": False}
            }).to_list(10)
            
            # If no specific department head found, fall back to directors
            if not dept_heads:
                dept_heads = await db.users.find({"role": "director", "is_active": {"$ne": False}}).to_list(10)
            
            for dept_head in dept_heads:
                await db.notifications.insert_one({
                    "notification_id": str(uuid.uuid4()),
                    "recipient_id": dept_head.get("employee_id"),
                    "title": f"Ticket Escalation - {routing}",
                    "message": f"Ticket #{ticket_id} from {store_name} is unresolved for {days_open} days. Category: {category.replace('_', ' ').title()}",
                    "type": "escalation",
                    "reference_type": "ticket",
                    "reference_id": ticket_id,
                    "priority": "high",
                    "is_read": False,
                    "created_at": now
                })
                notifications_created += 1
        
        # Check for escalation to leadership (pt.291 — company-wide trio 001 · 002 · 007, not every COO)
        if days_open >= coo_days and notify_on_escalation:
            from helpers.alert_routing import company_wide_ids
            for rid in sorted(await company_wide_ids()):
                await db.notifications.insert_one({
                    "notification_id": str(uuid.uuid4()),
                    "recipient_id": rid,
                    "title": "Critical Escalation - COO Review Required",
                    "message": f"Ticket #{ticket_id} is unresolved for {days_open} days. Immediate action required.",
                    "type": "escalation_coo",
                    "reference_type": "ticket",
                    "reference_id": ticket_id,
                    "priority": "urgent",
                    "is_read": False,
                    "created_at": now
                })
                notifications_created += 1
    
    return {
        "message": "SLA check completed",
        "notifications_created": notifications_created,
        "tickets_checked": len(tickets)
    }

@router.get("/notifications/summary/{employee_id}")
async def get_notification_summary(employee_id: str, request: Request):
    """Get notification summary by type"""
    require_self(request, employee_id)
    pipeline = [
        {"$match": {"recipient_id": employee_id, "is_read": False}},
        {"$group": {"_id": "$type", "count": {"$sum": 1}}},
    ]
    result = await db.notifications.aggregate(pipeline).to_list(20)
    
    summary = {item["_id"]: item["count"] for item in result}
    total = sum(summary.values())
    
    return {"summary": summary, "total_unread": total}



@router.get("/notifications-report", dependencies=[Depends(_notif_admin)])
async def get_notification_report():
    """Admin report: notification read/unread stats per employee."""
    # Use $ifNull to handle both field names (recipient_employee_id and recipient_id)
    pipeline = [
        {"$addFields": {
            "_emp": {"$ifNull": ["$recipient_employee_id", {"$ifNull": ["$recipient_id", "$employee_id"]}]}
        }},
        {"$match": {"_emp": {"$ne": None}}},
        {"$group": {
            "_id": {"emp": "$_emp", "read": "$is_read"},
            "count": {"$sum": 1}
        }},
        {"$sort": {"_id.emp": 1}}
    ]
    results = await db.notifications.aggregate(pipeline).to_list(2000)
    
    emp_map = {}
    for r in results:
        emp_id = r["_id"].get("emp")
        if not emp_id:
            continue
        if emp_id not in emp_map:
            emp_map[emp_id] = {"employee_id": emp_id, "total": 0, "read": 0, "unread": 0}
        cnt = r["count"]
        emp_map[emp_id]["total"] += cnt
        if r["_id"].get("read"):
            emp_map[emp_id]["read"] += cnt
        else:
            emp_map[emp_id]["unread"] += cnt
    
    # Enrich with employee names
    emp_ids = list(emp_map.keys())
    users = await db.users.find({"employee_id": {"$in": emp_ids}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1}).to_list(500)
    name_map = {u["employee_id"]: u for u in users}
    
    report = []
    for eid, data in emp_map.items():
        u = name_map.get(eid, {})
        data["name"] = u.get("name", "")
        data["role"] = u.get("role", "")
        data["department"] = u.get("department", "")
        data["read_pct"] = round(data["read"] / data["total"] * 100) if data["total"] > 0 else 0
        report.append(data)
    
    report.sort(key=lambda x: x["unread"], reverse=True)
    return report


# ============ Assessment Routing Helpers ============


# ============ Push Token Registration ============

class PushTokenRequest(BaseModel):
    employee_id: str
    push_token: str
    device_info: Optional[Dict[str, Any]] = None

@router.post("/push-tokens/register")
async def register_push_token_endpoint(body: PushTokenRequest, request: Request):
    """Register a device push token for an employee."""
    body.employee_id = actor_id(request)   # a phone is only ever registered to the person signed in on it
    from routes.push_service import register_push_token
    result = await register_push_token(body.employee_id, body.push_token, body.device_info)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Failed"))
    return {"message": "Push token registered", "success": True}

@router.delete("/push-tokens/{push_token}")
async def deactivate_push_token_endpoint(push_token: str):
    """Deactivate a push token (e.g., on logout)."""
    from routes.push_service import deactivate_push_token
    await deactivate_push_token(push_token)
    return {"message": "Push token deactivated", "success": True}

@router.get("/push-tokens/{employee_id}")
async def get_push_tokens_endpoint(employee_id: str, request: Request):
    """Get all active push tokens for an employee."""
    require_self(request, employee_id)
    from routes.push_service import get_employee_tokens
    tokens = await get_employee_tokens(employee_id)
    return {"employee_id": employee_id, "tokens": tokens, "count": len(tokens)}


# ============ WhatsApp Test Endpoint ============

class WhatsAppTestRequest(BaseModel):
    recipient_phone: str
    message: str

@router.post("/whatsapp/test-send", dependencies=[Depends(_notif_admin)])
async def whatsapp_test_send(body: WhatsAppTestRequest):
    """Test WhatsApp message sending (admin only)."""
    from routes.whatsapp_service import send_whatsapp_text
    result = await send_whatsapp_text(body.recipient_phone, body.message)
    return result


# ============ Notification Dispatch (manual trigger) ============

class NotificationDispatchRequest(BaseModel):
    event_type: str
    recipients: Dict[str, Any]
    data: Optional[Dict[str, Any]] = None

@router.post("/notification-center/dispatch", dependencies=[Depends(_notif_admin)])
async def dispatch_notification(body: NotificationDispatchRequest):
    """Manually dispatch a notification through the notification center."""
    from routes.notification_center import send_notification
    result = await send_notification(body.event_type, body.recipients, body.data)
    return result
