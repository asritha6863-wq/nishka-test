"""pt.604 — Shared mobiles: active staff records that carry the same mobile number (one phone used to get one message per record),
with one action — switch off the duplicate record (soft: is_active False, nothing deleted; Enable it again from the staff list).
Super Admin / 007 / portal admins / HR only."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.email_settings import normalize_phone_intl
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor, invalidate_user_cache
from routes.message_log import can_open

router = APIRouter(prefix="/api/shared-mobiles", tags=["shared-mobiles"])

FIELDS = (("official_mobile", "Official mobile"), ("mobile_number", "Mobile number"), ("personal_mobile", "Personal mobile"))
_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "department": 1, "branch_id": 1, "app_seen_at": 1, "is_admin": 1,
         **{f: 1 for f, _ in FIELDS}}
_ACTIVE = {"is_active": {"$ne": False}, "employment_status": {"$nin": ["RESIGNED", "TERMINATED"]}, "is_test_account": {"$ne": True}}


def _gate(request: Request) -> dict:
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not can_open(actor):
        raise HTTPException(status_code=403, detail="Shared mobiles is only for Super Admin, 007, portal admins and HR")
    return actor


def _locked(u: dict, actor: dict) -> str:
    if str(u.get("employee_id")) == str(actor.get("employee_id")):
        return "This is your own record"
    if is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or "")):
        return "Owner / Super Admin login — cannot be switched off here"
    return ""


def _numbers(u: dict, mode: str) -> list:
    """[(number, field label, used_for_messages)] — 'messages' = the number alerts go to (official → mobile → personal), 'all' = every field."""
    if mode != "all":
        raw = u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile")
        field = next((lbl for f, lbl in FIELDS if u.get(f)), "")
        n = normalize_phone_intl(raw)
        return [(n, field, True)] if n else []
    msg = normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile"))
    out = {}
    for f, lbl in FIELDS:
        n = normalize_phone_intl(u.get(f))
        if n:
            out.setdefault(n, []).append(lbl)
    return [(n, " · ".join(lbls), n == msg) for n, lbls in out.items()]


async def shared_groups(mode: str, actor: dict) -> list:
    by = {}
    async for u in db.users.find(_ACTIVE, _PROJ):
        for n, field, msg in _numbers(u, mode):
            by.setdefault(n, []).append({"employee_id": str(u.get("employee_id")), "name": u.get("name") or "", "role": u.get("role") or "",
                                         "designation": u.get("designation") or "", "department": u.get("department") or "", "branch": u.get("branch_id") or "",
                                         "field": field, "used_for_messages": msg, "last_seen": u.get("app_seen_at"), "locked": _locked(u, actor)})
    groups = [{"number": n, "count": len(p), "people": sorted(p, key=lambda x: x["employee_id"])} for n, p in by.items() if len({x["employee_id"] for x in p}) > 1]
    return sorted(groups, key=lambda g: (-g["count"], g["number"]))


@router.get("")
async def list_shared(request: Request, mode: str = "messages"):
    actor = _gate(request)
    mode = "all" if mode == "all" else "messages"
    groups = await shared_groups(mode, actor)
    return {"mode": mode, "groups": groups, "numbers": len(groups), "records": len({p["employee_id"] for g in groups for p in g["people"]})}


class SwitchOffIn(BaseModel):
    employee_id: str
    number: str
    reason: str = ""


@router.post("/switch-off")
async def switch_off(body: SwitchOffIn, request: Request):
    """Switch off ONE duplicate record from a shared-number group (soft, the 5-a-day safety lock applies, recorded in the audit log)."""
    from helpers.audit import log_audit
    from helpers.deactivation_guard import guard_deactivations
    from helpers.target_cleanup import remove_current_future_targets
    from routes.users import _bump_users_cache
    actor = _gate(request)
    eid = (body.employee_id or "").strip()
    u = await db.users.find_one({"employee_id": eid, **_ACTIVE}, _PROJ)
    if not u:
        raise HTTPException(status_code=404, detail="This staff record is not active any more")
    why = _locked(u, actor)
    if why:
        raise HTTPException(status_code=400, detail=why)
    group = next((g for g in await shared_groups("all", actor) if g["number"] == body.number), None)
    if not group or eid not in {p["employee_id"] for p in group["people"]}:
        raise HTTPException(status_code=400, detail="This record no longer shares that mobile number — refresh the list")
    others = [p for p in group["people"] if p["employee_id"] != eid]
    await guard_deactivations([eid])
    now = datetime.now(timezone.utc).isoformat()
    reason = (body.reason or "").strip()[:200] or "duplicate record — shares a mobile number"
    who = {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or ""}
    await db.users.update_one({"employee_id": eid}, {"$set": {"is_active": False, "deactivated_at": now, "deactivated_by": who, "deactivated_reason": reason,
                                                              "deactivated_via": "shared_mobiles"}})
    _bump_users_cache()
    invalidate_user_cache(eid)
    removed = await remove_current_future_targets(db, eid)
    kept = ", ".join(f"{p['name']} ({p['employee_id']})" for p in others[:4])
    await log_audit(who["employee_id"], "shared_mobile_switch_off", f"Switched off {u.get('name')} ({eid}) — shares +{body.number.lstrip('+')} with {kept}. Reason: {reason}",
                    ip_address=request.headers.get("x-forwarded-for", "").split(",")[0].strip())
    return {"ok": True, "message": f"{u.get('name') or eid} ({eid}) is switched off — they can no longer sign in or get messages. Enable them again from the staff list if needed.",
            "targets_removed": removed}
