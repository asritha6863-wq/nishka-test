"""pt.516 — one-shot, idempotent data fixes (owner's requests):
1. drop the manual WhatsApp number +971 50 367 4916 from every scheduled report;
2. TKT-2026-00028 (Jeby approved his own ticket) goes back to Vibin (006) for approval;
3. seed the Customer details (KYC) ticket type.
Run: cd /app/backend && python3 scripts/pt516_data_fixes.py"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from database import db  # noqa: E402

TID = "TKT-2026-00028"


async def drop_number() -> list:
    from helpers.email_settings import BLOCKED_REPORT_PHONES, normalize_phone_intl
    doc = await db.email_settings.find_one({}, {"_id": 1, "schedulers": 1})
    changed = []
    sch = (doc or {}).get("schedulers") or {}
    items = sch.items() if isinstance(sch, dict) else enumerate(sch)
    for k, v in items:
        keep = [p for p in (v.get("whatsapp_recipients") or []) if normalize_phone_intl(p) not in BLOCKED_REPORT_PHONES]
        if keep != (v.get("whatsapp_recipients") or []):
            await db.email_settings.update_one({"_id": doc["_id"]}, {"$set": {f"schedulers.{k}.whatsapp_recipients": keep}})
            changed.append(v.get("key") or k)
    return changed


async def revert_ticket() -> str:
    t = await db.tickets.find_one({"ticket_id": TID}, {"_id": 0, "status": 1, "approved_by": 1, "created_by": 1, "pending_approval_by": 1})
    if not t:
        return "not found"
    if t["status"] == "pending_approval":
        return "already pending approval"
    if t.get("approved_by") != t.get("created_by"):
        return f"left alone — approved by {t.get('approved_by')}, not self-approved"
    vibin = await db.users.find_one({"employee_id": "006"}, {"_id": 0, "name": 1})
    now = datetime.now(timezone.utc)
    await db.tickets.update_one({"ticket_id": TID}, {"$set": {
        "status": "pending_approval", "pending_approval_by": "006", "pending_approval_by_name": vibin["name"],
        "approved_by": None, "approved_by_name": None, "approved_at": None, "assigned_to": None, "assigned_to_name": None,
        "assigned_by": None, "assigned_at": None, "escalation_level": 0, "escalation_history": [], "updated_at": now}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": TID, "action": "approval_reverted", "old_value": t["status"], "new_value": "pending_approval",
                                         "performed_by": "system", "performed_by_name": "Nishka One", "created_at": now,
                                         "details": f"Self-approval by the requester undone (owner's instruction) — back with {vibin['name']} for approval"})
    try:
        from routes.ticket_escalation import notify_approver
        fresh = await db.tickets.find_one({"ticket_id": TID}, {"_id": 0, "attachments": 0})
        await notify_approver(fresh, "006", lead=f"{fresh.get('created_by_name')} raised '{fresh.get('title')}'. It was approved by the requester himself, so it is back with you for approval before IT picks it up.")
    except Exception as e:  # noqa: BLE001
        print("notify failed:", e)
    return "reverted → pending Vibin (006)"


async def main():
    from routes.tickets import ensure_device_request_type
    print("manual number removed from:", await drop_number())
    print(TID, ":", await revert_ticket())
    await ensure_device_request_type()
    print("KYC type seeded")


if __name__ == "__main__":
    asyncio.run(main())
