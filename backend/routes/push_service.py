"""
Push Notification Service for Nishka One.
Uses Expo Push Notifications API to send native mobile push notifications.
Handles device token registration and batch sending.
"""
import httpx
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from database import db

logger = logging.getLogger(__name__)

PUSH_TOKENS_COL = "push_tokens"
EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


async def register_push_token(employee_id: str, push_token: str, device_info: Optional[Dict] = None) -> Dict[str, Any]:
    """Register or update a push token for an employee."""
    if not push_token or not push_token.startswith("ExponentPushToken["):
        return {"success": False, "error": "Invalid Expo push token format"}

    doc = {
        "employee_id": employee_id,
        "push_token": push_token,
        "device_info": device_info or {},
        "active": True,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    await db[PUSH_TOKENS_COL].update_one(
        {"employee_id": employee_id, "push_token": push_token},
        {"$set": doc},
        upsert=True,
    )
    logger.info(f"Push token registered for employee {employee_id}")
    return {"success": True}


async def deactivate_push_token(push_token: str):
    """Deactivate a push token (e.g., when user logs out)."""
    await db[PUSH_TOKENS_COL].update_many(
        {"push_token": push_token},
        {"$set": {"active": False, "updated_at": datetime.now(timezone.utc).isoformat()}},
    )


async def get_employee_tokens(employee_id: str) -> List[str]:
    """Get all active push tokens for an employee."""
    tokens = []
    async for doc in db[PUSH_TOKENS_COL].find(
        {"employee_id": employee_id, "active": True}, {"_id": 0, "push_token": 1}
    ):
        tokens.append(doc["push_token"])
    return tokens


async def get_multiple_employee_tokens(employee_ids: List[str]) -> Dict[str, List[str]]:
    """Get active push tokens for multiple employees."""
    result: Dict[str, List[str]] = {}
    async for doc in db[PUSH_TOKENS_COL].find(
        {"employee_id": {"$in": employee_ids}, "active": True},
        {"_id": 0, "employee_id": 1, "push_token": 1},
    ):
        eid = doc["employee_id"]
        if eid not in result:
            result[eid] = []
        result[eid].append(doc["push_token"])
    return result


async def send_push_notification(
    push_tokens: List[str],
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
    sound: str = "default",
    badge: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Send push notification to one or more Expo push tokens.
    Uses the Expo Push Notifications API (free, no API key needed).
    """
    if not push_tokens:
        return {"success": False, "error": "No push tokens provided"}

    # Build messages (batch for multiple tokens)
    messages = []
    for token in push_tokens:
        msg: Dict[str, Any] = {
            "to": token,
            "title": title,
            "body": body,
            "sound": sound,
        }
        if data:
            msg["data"] = data
        if badge is not None:
            msg["badge"] = badge
        messages.append(msg)

    # Send in batches of 100 (Expo API limit)
    total_sent = 0
    errors = []
    for i in range(0, len(messages), 100):
        batch = messages[i : i + 100]
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    EXPO_PUSH_URL,
                    json=batch,
                    headers={
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                    },
                    timeout=15.0,
                )

            if response.status_code == 200:
                result = response.json()
                tickets = result.get("data", [])
                for ticket in tickets:
                    if ticket.get("status") == "ok":
                        total_sent += 1
                    elif ticket.get("status") == "error":
                        errors.append(ticket.get("message", "Unknown error"))
                        # Deactivate invalid tokens
                        if ticket.get("details", {}).get("error") == "DeviceNotRegistered":
                            token_idx = tickets.index(ticket)
                            if token_idx < len(batch):
                                await deactivate_push_token(batch[token_idx]["to"])
            else:
                errors.append(f"HTTP {response.status_code}: {response.text[:200]}")

        except Exception as e:
            errors.append(str(e))

    logger.info(f"Push sent: {total_sent}/{len(messages)} delivered, {len(errors)} errors")
    return {
        "success": total_sent > 0,
        "sent": total_sent,
        "total": len(messages),
        "errors": errors[:5] if errors else [],
    }


async def send_push_to_employees(
    employee_ids: List[str],
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Convenience: Send push notification to employees by their IDs.
    Resolves tokens automatically.
    """
    tokens_map = await get_multiple_employee_tokens(employee_ids)
    all_tokens = []
    for tokens in tokens_map.values():
        all_tokens.extend(tokens)

    if not all_tokens:
        return {"success": False, "error": "No push tokens found for given employees", "sent": 0}

    return await send_push_notification(all_tokens, title, body, data)
