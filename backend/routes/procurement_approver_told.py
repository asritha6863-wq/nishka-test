"""pt.626 — a purchase request waiting for approval: what each approver of the present step was sent (WhatsApp / e-mail /
app bell), when, and whether it went — the same block a ticket has (pt.625), read from the procurement alert log."""
from datetime import timedelta
from typing import Optional

from database import db
from routes.ticket_approver_alerts import _person, _utc

WHAT = {"first": "When the request reached them", "again": "Sent again", "aging": "Reminder — waiting too long"}
KINDS = ("approval_needed", "aging_approver")


def _res(v) -> Optional[str]:
    """The procurement log's own wording → the one `say()` knows ('sent (to)' → 'sent'; an unresolved joint e-mail → not sent)."""
    s = str(v or "")
    for tail in (" (to)", " (cc)"):
        if s.endswith(tail):
            s = s[:-len(tail)]
    return None if s in ("", "to", "cc") else s


async def told(pr: dict, people: list) -> Optional[dict]:
    ids = [str(p.get("employee_id")) for p in people or [] if p.get("employee_id")]
    if not ids or not pr.get("pr_id"):
        return None
    since = _utc(pr.get("stage_since"))
    logs = await db.proc_notify_log.find({"pr_id": pr["pr_id"], "kind": {"$in": list(KINDS)}, "stage": pr.get("status")},
                                         {"_id": 0, "kind": 1, "at": 1, "recipients": 1}).sort("at", 1).to_list(80)
    if since:   # an earlier visit to this same step (sent back, then here again) is left out
        logs = [x for x in logs if x.get("at") and _utc(x["at"]) >= since - timedelta(minutes=2)]
    bells: dict = {}
    async for n in db.notifications.find({"recipient_employee_id": {"$in": ids}, "reference_id": pr["pr_id"], "notification_type": {"$regex": "^proc_"}},
                                         {"_id": 0, "recipient_employee_id": 1, "created_at": 1, "is_read": 1}).sort("created_at", 1):
        if not since or _utc(n["created_at"]) >= since - timedelta(minutes=2):
            bells.setdefault(n["recipient_employee_id"], []).append(n)
    out = []
    for p in people:
        eid, entries = str(p.get("employee_id") or ""), []
        if not eid:
            continue
        for x in logs:
            rc = next((r for r in x.get("recipients") or [] if str(r.get("employee_id")) == eid), None)
            if rc:
                why = "aging" if x["kind"] == "aging_approver" else "again" if any(e["why"] != "aging" for e in entries) else "first"
                entries.append({"at": x["at"], "why": why, "whatsapp": _res(rc.get("whatsapp")), "email": _res(rc.get("email"))})
        out.append(_person(eid, p.get("name") or eid, {"log": entries} if entries else None, bells.get(eid, []), [], what=WHAT, reminders=False))
    return {"people": out}
