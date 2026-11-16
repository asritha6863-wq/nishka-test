"""Notification helper functions."""
from datetime import datetime
from typing import Dict, List, Optional
import uuid

from database import db


async def create_notification(
    title: str,
    message: str,
    notification_type: str,
    recipient_employee_id: Optional[str] = None,
    recipient_role: Optional[str] = None,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None
) -> Dict:
    """Create a notification for a specific user or all users with a specific role"""
    from helpers import delivery_trial  # pt.531 — scheduled-job trial: in-app goes to the trial person only
    if delivery_trial.active():
        ids = [recipient_employee_id] if recipient_employee_id else [u["employee_id"] for u in await db.users.find({"role": recipient_role, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1}).to_list(1000)]
        await delivery_trial.inapp(ids, title, message, notification_type, reference_type, reference_id)
        return {"title": title, "trial": True}
    notification_dict = {
        "notification_id": str(uuid.uuid4()),
        "title": title,
        "message": message,
        "notification_type": notification_type,
        "reference_type": reference_type,
        "reference_id": reference_id,
        "is_read": False,
        "created_at": datetime.utcnow()
    }
    
    if recipient_employee_id:
        notification_dict["recipient_employee_id"] = recipient_employee_id
        await db.notifications.insert_one(notification_dict.copy())
        _push([recipient_employee_id], title, message, reference_type, reference_id, notification_type)
    elif recipient_role:
        users = await db.users.find({"role": recipient_role, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1}).to_list(1000)
        for user in users:
            notif = notification_dict.copy()
            notif["notification_id"] = str(uuid.uuid4())
            notif["recipient_employee_id"] = user["employee_id"]
            await db.notifications.insert_one(notif)
        _push([u["employee_id"] for u in users], title, message, reference_type, reference_id, notification_type)
    
    return notification_dict


def _push(ids, title, message, reference_type, reference_id, notification_type):
    """pt.425 — every in-app notification also goes to the person's phone (browser push / Expo push), fire-and-forget."""
    try:
        from helpers.push import kick_push
        kick_push(ids, title, message, reference_type, reference_id, notification_type or "")
    except Exception:  # noqa: BLE001
        pass


async def create_bulk_notifications(
    employee_ids: List[str],
    title: str,
    message: str,
    notification_type: str,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None
) -> int:
    """Create notifications for multiple specific users"""
    from helpers import delivery_trial
    if delivery_trial.active():
        return await delivery_trial.inapp(list(employee_ids), title, message, notification_type, reference_type, reference_id)
    count = 0
    for emp_id in employee_ids:
        notification_dict = {
            "notification_id": str(uuid.uuid4()),
            "recipient_employee_id": emp_id,
            "title": title,
            "message": message,
            "notification_type": notification_type,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "is_read": False,
            "created_at": datetime.utcnow()
        }
        await db.notifications.insert_one(notification_dict)
        count += 1
    _push(list(employee_ids), title, message, reference_type, reference_id, notification_type)
    return count
