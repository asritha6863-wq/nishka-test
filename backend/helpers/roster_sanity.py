"""pt.279 — Roster sanity alert.

When HR (or a test session…) ticks "Always include in Sales Targets" for someone the
base rule says is NOT a seller (Head-Office staff, IT / Finance / Marketing, a Store
Director), warn HR by WhatsApp + in-app so it can't slip onto a Set-Targets roster
unnoticed (the Shanbacker-in-Jeby's-roster case). Every alert is logged.
"""
import logging
import uuid
from datetime import datetime, timezone

from database import db
from helpers.email_settings import normalize_phone_intl
from helpers.notifications import create_bulk_notifications

logger = logging.getLogger(__name__)
LOG = "roster_sanity_log"
_ACTIVE = {"is_active": {"$ne": False}}


async def hr_people() -> list:
    q = {**_ACTIVE, "$or": [{"role": "hr"}, {"department": {"$regex": "HUMAN RESOURCE|^HR$", "$options": "i"}}]}
    out = []
    async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1}):
        out.append({"employee_id": str(u["employee_id"]), "name": u.get("name") or "",
                    "mobile": normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile"))})
    return out


async def alert_roster_override(target: dict, actor: dict, reason: str) -> dict:
    """WhatsApp + in-app to HR: `target` was force-added to the Set-Targets roster."""
    from routes.whatsapp_service import send_whatsapp_text
    name, eid = target.get("name") or "", str(target.get("employee_id") or "")
    who = f"{actor.get('name') or actor.get('employee_id') or 'someone'} ({actor.get('employee_id')})" if actor else "an unknown session"
    desc = " · ".join(x for x in (target.get("designation"), target.get("department"), (target.get("branch_id") or target.get("branch"))) if x)
    title = f"Roster check · {name} added to Sales Targets"
    text = (f"⚠ Sales-target roster check | {name} ({eid}) — {desc or 'no role details'} — was force-added to the Set Sales Targets roster by {who}. "
            f"Reason it needed the override: {reason}. If this is a mistake, untick “Always include in Sales Targets” in Employee Management → Edit.")
    people = await hr_people()
    rows = []
    for p in people:
        row = {"employee_id": p["employee_id"], "name": p["name"], "whatsapp": "no mobile"}
        if p["mobile"]:
            try:
                r = await send_whatsapp_text(p["mobile"], text)
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            except Exception as e:  # noqa: BLE001
                row["whatsapp"] = f"failed: {e}"
        rows.append(row)
    if rows:
        try:
            await create_bulk_notifications([r["employee_id"] for r in rows], title, text.split(" | ", 1)[-1][:400], "roster_sanity",
                                            reference_type="employee", reference_id=eid)
        except Exception as e:  # noqa: BLE001
            logger.warning("[roster-sanity] in-app notification failed: %s", e)
    doc = {"log_id": str(uuid.uuid4()), "at": datetime.now(timezone.utc).isoformat(), "employee_id": eid, "name": name, "reason": reason,
           "by": str((actor or {}).get("employee_id") or ""), "by_name": (actor or {}).get("name"), "recipients": rows, "message": text}
    await db[LOG].insert_one(doc)
    doc.pop("_id", None)
    return doc
