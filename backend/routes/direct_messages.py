"""pt.289 — "Message on Nishka": a lightweight in-app direct message so
colleagues can reach each other without seeing phone numbers or e-mails.
Delivered as a notification (+ push) and kept in `direct_messages` for the thread."""
from datetime import datetime, timezone
from typing import Optional
import os
import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from helpers.notifications import create_notification
from helpers.session_auth import current_actor
from routes.push_service import send_push_to_employees

router = APIRouter(prefix="/api/messages", tags=["Direct Messages"])

_USER_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "is_active": 1}


class DirectMessageIn(BaseModel):
    to_employee_id: str = Field(min_length=1, max_length=20)
    text: str = Field(min_length=1, max_length=600)


def _me(request: Request) -> dict:
    actor = current_actor(request)
    if not actor or not actor.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


def _clean(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


@router.post("")
async def send_message(body: DirectMessageIn, request: Request):
    actor = _me(request)
    me = str(actor["employee_id"])
    to = body.to_employee_id.strip()
    if to == me:
        raise HTTPException(status_code=400, detail="You cannot message yourself")
    recipient = await db.users.find_one({"employee_id": to, "is_active": {"$ne": False}}, _USER_PROJ)
    if not recipient:
        raise HTTPException(status_code=404, detail="Colleague not found")
    sender = await db.users.find_one({"employee_id": me}, _USER_PROJ) or {}
    sender_name = sender.get("name") or actor.get("name") or me
    text = body.text.strip()
    now = datetime.now(timezone.utc)
    msg = {
        "message_id": uuid.uuid4().hex, "from_employee_id": me, "from_name": sender_name,
        "to_employee_id": to, "to_name": recipient.get("name"), "text": text,
        "created_at": now.isoformat(), "read_at": None,
    }
    await db.direct_messages.insert_one(dict(msg))
    await create_notification(
        title=f"Message from {sender_name}", message=text, notification_type="direct_message",
        recipient_employee_id=to, reference_type="dm", reference_id=me,
    )
    if os.environ.get("SAFETY_MODE", "false").strip().lower() not in ("true", "1", "yes"):
        try:
            await send_push_to_employees([to], f"{sender_name} · Nishka", text[:140], data={"type": "direct_message", "from": me})
        except Exception:
            pass
    return {"ok": True, "message": msg}


@router.get("/with/{other_id}")
async def thread_with(other_id: str, request: Request, limit: int = 50):
    """Latest messages between the signed-in user and `other_id` (oldest → newest)."""
    me = str(_me(request)["employee_id"])
    q = {"$or": [{"from_employee_id": me, "to_employee_id": other_id}, {"from_employee_id": other_id, "to_employee_id": me}]}
    rows = await db.direct_messages.find(q, {"_id": 0}).sort("created_at", -1).limit(min(limit, 200)).to_list(200)
    now = datetime.now(timezone.utc).isoformat()
    await db.direct_messages.update_many({"from_employee_id": other_id, "to_employee_id": me, "read_at": None}, {"$set": {"read_at": now}})
    other = await db.users.find_one({"employee_id": other_id}, _USER_PROJ) or {}
    return {"me": me, "other": {"employee_id": other_id, "name": other.get("name") or other_id, "designation": other.get("designation")},
            "messages": list(reversed(rows))}


@router.get("/unread-count")
async def unread_count(request: Request):
    me = str(_me(request)["employee_id"])
    n = await db.direct_messages.count_documents({"to_employee_id": me, "read_at": None})
    return {"unread": n}
