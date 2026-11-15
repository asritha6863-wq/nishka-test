"""pt.524 — safety lock: never switch off (deactivate / mark resigned) more than 5 employees in one UAE day, whatever the path
(Excel active-list / resigned-list import, Employee Management deactivate, status edits). Mass deletes are refused outright."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from database import db

DAILY_MAX = 5
UAE = timezone(timedelta(hours=4))


def _today_start_utc_iso() -> str:
    start = datetime.now(UAE).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return start.replace(tzinfo=None).isoformat()


async def deactivated_today() -> int:
    return await db.users.count_documents({"is_active": False, "deactivated_at": {"$gte": _today_start_utc_iso()}})


async def guard_deactivations(employee_ids) -> None:
    """Raise 409 (nothing changed) when switching these people off would pass 5 in today's UAE day."""
    ids = [str(i) for i in dict.fromkeys(employee_ids or []) if str(i or "").strip()]
    if not ids:
        return
    done = await deactivated_today()
    if done + len(ids) <= DAILY_MAX:
        return
    names = [u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids[:10]}}, {"_id": 0, "employee_id": 1, "name": 1})]
    raise HTTPException(status_code=409, detail=(
        f"Safety lock: at most {DAILY_MAX} employees can be switched off in one day — {done} already today, this would switch off "
        f"{len(ids)} more ({', '.join(names)}{' …' if len(ids) > 10 else ''}). Nothing was changed. Split it over several days, "
        f"or check the file: an 'Active List' upload switches off everyone who is NOT in the file."))


async def refuse_mass_delete() -> None:
    if await db.users.count_documents({"employee_id": {"$ne": "superadmin"}}) > DAILY_MAX:
        raise HTTPException(status_code=409, detail="Safety lock: clearing all employees is blocked on a live system. Use the normal Excel import instead.")
