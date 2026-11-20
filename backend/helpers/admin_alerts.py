"""pt.560 — one alert for the people who fix access / link problems: Javeed (007) on WhatsApp + in-app, every admin in-app + e-mail.
qa=True (QA / test data) → only the QA admin's bell, never real people. Every send is logged in admin_alert_log."""
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

from database import db

logger = logging.getLogger(__name__)
JAVEED = "007"
LOG = "admin_alert_log"


def qa_admin_id() -> str:
    return os.environ.get("QA_ADMIN_ID") or "9001"


async def _people(qa: bool) -> list:
    from routes.procurement_alerts import _contacts
    if qa:
        return [{**p, "admin": True} for p in await _contacts({"employee_id": qa_admin_id()})]
    admins = await _contacts({"$or": [{"is_admin": True}, {"role": "superadmin"}], "is_test_account": {"$ne": True}})
    out = {p["employee_id"]: {**p, "admin": True} for p in admins}
    for p in await _contacts({"employee_id": JAVEED}):
        out.setdefault(p["employee_id"], {**p, "admin": False})
    return list(out.values())


async def send(*, kind: str, title: str, message: str, wa_text: str, subject: str, html: str, ref: Optional[tuple] = None, qa: bool = False) -> list:
    from helpers.notifications import create_notification
    from routes.email_service import send_email
    from routes.whatsapp_service import send_whatsapp_text
    rows = []
    for p in await _people(qa):
        eid = p["employee_id"]
        row = {"employee_id": eid, "name": p.get("name"), "inapp": "sent", "email": None, "whatsapp": None}
        try:
            await create_notification(title=title, message=message, notification_type=kind, recipient_employee_id=eid,
                                      reference_type=(ref or (None, None))[0], reference_id=(ref or (None, None))[1])
        except Exception as e:  # noqa: BLE001
            row["inapp"] = f"failed: {e}"
        if p["admin"] and p.get("email") and not qa:
            try:
                r = await send_email([p["email"]], subject, html)
                row["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason')}"
            except Exception as e:  # noqa: BLE001
                row["email"] = f"failed: {e}"
        if eid == JAVEED and p.get("mobile") and not qa:
            try:
                r = await send_whatsapp_text(p["mobile"], wa_text, context={"module": "helpers.admin_alerts", "kind": kind, "employee_id": eid})
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason')}"
            except Exception as e:  # noqa: BLE001
                row["whatsapp"] = f"failed: {e}"
        rows.append(row)
    await db[LOG].insert_one({"alert_id": str(uuid.uuid4()), "kind": kind, "title": title, "qa": qa, "rows": rows, "at": datetime.now(timezone.utc).isoformat()})
    logger.info("[admin-alerts] %s → %s", kind, [(r["employee_id"], r["inapp"], r["email"], r["whatsapp"]) for r in rows])
    return rows
