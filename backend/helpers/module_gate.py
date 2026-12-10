"""pt.628 — one server-side answer to "is this module switched on for this person?" — the Permission Center's own rule
(role matrix → built-in rule → the tick on the person), kept for 30 seconds so chat polling does not re-read it every time."""
import time
from datetime import datetime, timezone

from fastapi import HTTPException, Request

from database import db

TTL = 30
FLAG = "pt628_locked_overrides"
_seen: dict = {}


async def module_on(eid: str, key: str) -> bool:
    from helpers.permissions import verify_permission
    eid = str(eid or "")
    if not eid:
        return False
    now, hit = time.monotonic(), _seen.get((eid, key))
    if hit and now - hit[0] < TTL:
        return hit[1]
    ok = bool(await verify_permission(eid, key, "view"))
    if len(_seen) > 5000:
        _seen.clear()
    _seen[(eid, key)] = (now, ok)
    return ok


def clear() -> None:
    _seen.clear()


def off(label: str) -> HTTPException:
    return HTTPException(status_code=403, detail=f"{label} is not switched on for you — the admin can tick it in the Permission Center")


def gate(key: str, label: str):
    """Router / route dependency: signed in, and the module is on for them."""
    async def dep(request: Request):
        from helpers.session_auth import current_actor
        eid = str((current_actor(request) or {}).get("employee_id") or "")
        if not eid:
            raise HTTPException(status_code=401, detail="Please sign in to continue")
        if not await module_on(eid, key):
            raise off(label)
    return dep


async def keep_for_locked() -> dict:
    """Once: a person locked to "ticked only" keeps what they had before these lines existed — Team Chat, their own
    trainings, and the helpdesk boards their job already gave them (a lock revokes every line it does not list)."""
    from pymongo.errors import DuplicateKeyError
    from helpers.rbac_rules import BOARD_RULES
    try:
        await db.proc_flags.insert_one({"_id": FLAG, "at": datetime.now(timezone.utc).isoformat()})
    except DuplicateKeyError:
        return {"skipped": "done before"}
    rows = []
    async for o in db.user_rbac_overrides.find({"locked": True}, {"_id": 0, "employee_id": 1, "permissions": 1}):
        have = o.get("permissions") or {}
        u = await db.users.find_one({"employee_id": o["employee_id"]}, {"_id": 0, "profile_picture": 0}) or {}
        add = {k: ["view"] for k in ("chat", "training") if k not in have}
        for k, rule in BOARD_RULES.items():
            if k not in have and u and await rule(u):
                add[k] = ["view"]
        if add:
            await db.user_rbac_overrides.update_one({"employee_id": o["employee_id"]}, {"$set": {f"permissions.{k}": v for k, v in add.items()}})
            rows.append({"employee_id": o["employee_id"], "kept": sorted(add)})
    await db.proc_flags.update_one({"_id": FLAG}, {"$set": {"rows": rows}})
    clear()
    return {"rows": rows}


FLAG_634 = "pt634_my_duty_locked"


async def keep_my_duty_for_locked() -> dict:
    """pt.634 — once: a person locked to "ticked only" gets My Duty (own duties + swaps) like every employee; an admin can untick it."""
    from pymongo.errors import DuplicateKeyError
    try:
        await db.proc_flags.insert_one({"_id": FLAG_634, "at": datetime.now(timezone.utc).isoformat()})
    except DuplicateKeyError:
        return {"skipped": "done before"}
    q = {"locked": True, "permissions.my_duty": {"$exists": False}}
    ids = [o["employee_id"] async for o in db.user_rbac_overrides.find(q, {"_id": 0, "employee_id": 1})]
    if ids:
        await db.user_rbac_overrides.update_many({**q, "employee_id": {"$in": ids}}, {"$set": {"permissions.my_duty": ["view", "swap"]}})
    await db.proc_flags.update_one({"_id": FLAG_634}, {"$set": {"rows": ids}})
    clear()
    return {"rows": ids}
