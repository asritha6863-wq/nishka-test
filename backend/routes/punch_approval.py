"""pt.502 — anyone punching in at a store that is NOT one of their punch-in places: the punch is saved as pending and their own
manager gets a WhatsApp + bell with a one-tap Approve / Reject page (no sign-in, single use, 48 h, reject needs a reason).
pt.508 — new requests go through routes.approval_engine (WhatsApp once 24 h, e-mail buttons 48 h, e-mail reminders); the
/punch-decide/ pages below only serve links sent before that.
Approve → the punch stands ("other store — approved"); reject → the punch is cancelled and the person is told why."""
import hashlib
import hmac
import html
import logging
import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Form
from fastapi.responses import HTMLResponse

from database import db
from routes.procurement_quick_decide import _page, _hhmm, _utc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/attendance", tags=["Punch approval"])
TOKENS = "attendance_punch_tokens"
HOURS = 48
FALLBACK_APPROVER = "007"
HEAD = "Nishka One · Attendance"


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), ("punch:" + raw).encode(), hashlib.sha256).hexdigest()


def _base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


async def approver_for(user: dict) -> Optional[dict]:
    """Their own manager → their director → 007; never the person themselves. A QA test account only ever reaches QA accounts."""
    eid = str(user.get("employee_id") or "")
    only_qa = {"is_test_account": True} if user.get("is_test_account") else {}
    for cand in (user.get("manager_id"), user.get("director_id"), FALLBACK_APPROVER):
        cand = str(cand or "").strip()
        if cand and cand != eid:
            u = await db.users.find_one({"employee_id": cand, "is_active": {"$ne": False}, **only_qa}, {"_id": 0, "employee_id": 1, "name": 1})
            if u:
                return u
    return None


async def request_approval(user: dict, attendance_id: str, store: str, when: str) -> Optional[dict]:
    """Store the pending approval on the punch and ask the approver (pt.508 engine: WhatsApp once with a 24 h one-tap link,
    e-mail with Approve / Reject buttons, e-mail reminders every 48 h). Returns the approval block (or None — nobody to ask)."""
    ap = await approver_for(user)
    if not ap:
        return None
    now = datetime.now(timezone.utc)
    block = {"status": "pending", "store": store, "approver_id": ap["employee_id"], "approver_name": ap.get("name"), "requested_at": now.isoformat()}
    name = user.get("name") or user.get("employee_id")
    try:
        from routes import approval_engine
        await db.attendance.update_one({"attendance_id": attendance_id}, {"$set": {"punch_approval": block}})
        await approval_engine.request("punch", attendance_id, ap["employee_id"], head=f"Approve punch-in · {name}",
                                      lead=f"{name} punched in at {when} at {store}, which is not one of their punch-in places.",
                                      notif_type="attendance_punch_approval", reference_type="attendance", reference_id=attendance_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("[punch-approval] notify %s failed: %s", ap["employee_id"], e)
    return block


async def decide(att: dict, approver_id: str, action: str, note: str) -> str:
    """Approve → the punch stands ("other store — approved"); reject → the punch is cancelled and the person is told why."""
    from routes.duty_roster import _notify
    now = datetime.now(timezone.utc)
    pa = att.get("punch_approval") or {}
    store = pa.get("store") or ""
    ap = await db.users.find_one({"employee_id": approver_id}, {"_id": 0, "name": 1}) or {}
    ap_name = ap.get("name") or approver_id
    decided = {"punch_approval.status": "approved" if action == "approve" else "rejected", "punch_approval.decided_at": now.isoformat(),
               "punch_approval.decided_by": approver_id, "punch_approval.decided_by_name": ap_name, "punch_approval.note": note}
    if action == "approve":
        await db.attendance.update_one({"attendance_id": att["attendance_id"]}, {"$set": {**decided, "geo_status": "other_store_approved"}})
        msg = f"{ap_name.split()[0].title()} approved your punch-in at {store} ({_when(att)})."
    else:
        await db.attendance.update_one({"attendance_id": att["attendance_id"]}, {"$set": {**decided, "status": "punch_rejected", "rejected_check_in_time": att.get("check_in_time"), "check_in_time": None}})
        msg = f"{ap_name.split()[0].title()} rejected your punch-in at {store} ({_when(att)}): {note}. Please punch in at one of your own stores."
    try:
        await _notify(att["employee_id"], "Punch-in approved" if action == "approve" else "Punch-in rejected", msg, "attendance_punch_decision")
    except Exception as e:  # noqa: BLE001
        logger.warning("[punch-approval] notify employee failed: %s", e)
    return msg


def _state(rec: dict, att: Optional[dict]) -> str:
    if not att:
        return "gone"
    if rec.get("used_at"):
        return "used"
    if datetime.now(timezone.utc) > _utc(rec["expires_at"]):
        return "expired"
    if (att.get("punch_approval") or {}).get("status") != "pending":
        return "moved"
    return "ok"


def _closed(state: str) -> HTMLResponse:
    msg = {"used": ("✓ Already recorded", "You already decided on this punch from this link."),
           "expired": ("This link has expired", f"One-tap links last {HOURS} hours. Ask HR to review the punch in Attendance → Punch review."),
           "moved": ("Nothing to decide", "This punch was already approved or rejected.")}.get(state, ("This link is not valid", "It may have expired."))
    return _page(msg[0], f"<h1>{msg[0]}</h1><p>{msg[1]}</p>", 410 if state != "gone" else 404, head=HEAD)


def _when(att: dict) -> str:
    ci = att.get("check_in_time")
    return _hhmm(ci) if isinstance(ci, datetime) else str(att.get("date") or "")


@router.get("/punch-decide/{token}", response_class=HTMLResponse)
async def punch_decide_page(token: str):
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        return _closed("gone")
    att = await db.attendance.find_one({"attendance_id": rec["attendance_id"]}, {"_id": 0, "selfie_image": 0})
    state = _state(rec, att)
    if state != "ok":
        return _closed(state)
    u = await db.users.find_one({"employee_id": rec["employee_id"]}, {"_id": 0, "name": 1, "designation": 1, "branch_id": 1}) or {}
    ap = await db.users.find_one({"employee_id": rec["approver_id"]}, {"_id": 0, "name": 1}) or {}
    rows = [("Employee", f"{u.get('name') or rec['employee_id']} (#{rec['employee_id']})"), ("Role", u.get("designation") or "—"), ("Home store", u.get("branch_id") or "—"),
            ("Punched in at", rec["store"]), ("Time", f"{_when(att)} GST")]
    dl = "".join(f"<dt>{html.escape(str(k))}</dt><dd>{html.escape(str(v))}</dd>" for k, v in rows)
    body = (f"<h1>Approve this punch-in?</h1><dl>{dl}</dl><div class='note amber'>{html.escape(rec['store'])} is not one of their punch-in places.</div>"
            f"<p class='muted'>Deciding as <b>{html.escape(ap.get('name') or rec['approver_id'])}</b> · this link works once and expires {_hhmm(rec['expires_at'])} GST.</p>"
            f"<form method='post' data-testid='punch-decide-form'><div class='lbl'>Reason (required to reject)</div><textarea name='note' placeholder='Why is this punch not OK?' data-testid='punch-decide-note'></textarea>"
            f"<button class='ok' name='action' value='approve' data-testid='punch-decide-approve'>✓ Approve punch</button>"
            f"<button class='rej' name='action' value='reject' data-testid='punch-decide-reject'>✕ Reject</button></form>")
    return _page("Approve punch-in", body, head=HEAD)


@router.post("/punch-decide/{token}", response_class=HTMLResponse)
async def punch_decide(token: str, action: str = Form(...), note: str = Form("")):
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        return _closed("gone")
    att = await db.attendance.find_one({"attendance_id": rec["attendance_id"]}, {"_id": 0, "selfie_image": 0})
    state = _state(rec, att)
    if state != "ok":
        return _closed(state)
    if action not in ("approve", "reject"):
        return _page("Not allowed", "<h1 class='bad'>Unknown action</h1>", 400, head=HEAD)
    note = (note or "").strip()[:300]
    if action == "reject" and not note:
        back = f"<a class='alt' href='{html.escape(f'{_base()}/api/attendance/punch-decide/{token}')}' data-testid='punch-decide-retry'>← Back</a>"
        return _page("Reason needed", f"<h1 class='bad'>Please add a short reason</h1><p data-testid='punch-decide-error'>The employee sees why the punch was rejected.</p>{back}", 400, head=HEAD)
    now = datetime.now(timezone.utc)
    if not await db[TOKENS].find_one_and_update({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": now, "action": action}}):
        return _closed("used")
    ap = await db.users.find_one({"employee_id": rec["approver_id"]}, {"_id": 0, "name": 1}) or {}
    ap_name = ap.get("name") or rec["approver_id"]
    msg = await decide(att, rec["approver_id"], action, note)
    head = "✓ Punch approved" if action == "approve" else "✕ Punch rejected"
    return _page(head, f"<h1 class='{'good' if action == 'approve' else 'bad'}'>{head}</h1><p data-testid='punch-decide-done'>{html.escape(msg)}</p>"
                       f"<p class='muted'>Recorded at {_hhmm(now)} GST under {html.escape(ap_name)}.</p>", head=HEAD)
