"""pt.491 — extra data for the Nishka AI assistant (app, portal AND the WhatsApp reply channel): today's duty roster per
store (who is on the morning / evening / full-day shift, off, on leave) and the scheme COLLECTION for a month (instalments
due vs collected). Both are scoped to the asker's stores exactly like every other assistant answer."""
from datetime import date, timedelta
from typing import Any, Dict, Optional

from database import db
from helpers.branch_scope import normalize_branch

KIND_LABEL = {"morning": "morning (split) shift", "evening": "evening / afternoon shift", "full": "full-day shift"}


def _day(spec: Dict[str, Any], today: date) -> date:
    ref = str(spec.get("date_ref") or spec.get("date_from") or "").strip().lower()
    if ref in ("", "today"):
        return today
    if ref == "tomorrow":
        return today + timedelta(days=1)
    if ref == "yesterday":
        return today - timedelta(days=1)
    try:
        return date.fromisoformat(ref[:10])
    except ValueError:
        return today


async def _stores(spec: Dict[str, Any], allowed) -> tuple:
    branch = normalize_branch(spec.get("branch") or "") if spec.get("branch") else None
    if branch and allowed is not None and branch not in allowed:
        return None, f"{branch} is outside your branch scope."
    if branch:
        return [branch], None
    if allowed is not None:
        return sorted(allowed), None
    out = set()
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1}):
        b = normalize_branch(str(m.get("value") or ""))
        if b and b not in ("HO", "HEAD OFFICE"):
            out.add(b)
    return sorted(out), None


async def duty_roster_data(spec: Dict[str, Any], allowed, now) -> Dict[str, Any]:
    from routes.duty_roster import LEAVE, OFF, ROSTERS, _scope_q, _shift_kind, _shifts
    day = _day(spec, now.date()).isoformat()
    stores, err = await _stores(spec, allowed)
    if err:
        return {"intent": "duty_roster", "error": err}
    shifts = {s["shift_id"]: s for s in await _shifts()}
    kinds = {sid: _shift_kind(s) for sid, s in shifts.items()}
    times = {sid: " & ".join(f"{x.get('start')}–{x.get('end')}" for x in (s.get("slots") or [])) for sid, s in shifts.items()}
    sq = await _scope_q()
    out = []
    for b in stores:
        r = await db[ROSTERS].find_one({"branch": b, "days": day, "status": "published", **sq}, {"_id": 0, "entries": 1, "roster_id": 1, "date_from": 1, "date_to": 1}, sort=[("date_from", -1)])
        if not r:
            dr = await db[ROSTERS].find_one({"branch": b, "days": day, "status": {"$in": ["draft", "pending_director", "rejected"]}, **sq},
                                            {"_id": 0, "status": 1, "created_by_name": 1}, sort=[("date_from", -1)])
            out.append({"store": b, "published": False,
                        "note": (f"roster for this day is not published yet ({str(dr.get('status')).replace('_', ' ')} by {dr.get('created_by_name') or 'the store'})" if dr else "no roster planned for this day")})
            continue
        eids = [e for e, days in (r.get("entries") or {}).items() if (days or {}).get(day)]
        names = {u["employee_id"]: (u.get("name") or "").title() async for u in db.users.find({"employee_id": {"$in": eids}}, {"_id": 0, "employee_id": 1, "name": 1})}
        groups: Dict[str, list] = {"morning": [], "evening": [], "full": [], "weekly_off": [], "leave": []}
        for e in eids:
            code = r["entries"][e][day]
            key = "weekly_off" if code == OFF else ("leave" if code == LEAVE else kinds.get(code, "full"))
            groups.setdefault(key, []).append(names.get(e) or e)
        on_duty = len(groups["morning"]) + len(groups["evening"]) + len(groups["full"])
        out.append({"store": b, "published": True, "on_duty": on_duty, "counts": {k: len(v) for k, v in groups.items()},
                    "staff": {k: sorted(v) for k, v in groups.items() if v}, "week": f"{r.get('date_from')} → {r.get('date_to')}"})
    return {"intent": "duty_roster", "date": day, "stores": out,
            "shifts": [{"name": s.get("name"), "kind": KIND_LABEL.get(kinds[sid], kinds[sid]), "time": times[sid]} for sid, s in shifts.items()],
            "note": "morning = split shift (starts before 1 pm), evening = afternoon shift (starts 1 pm or later), full = direct full-day shift. Staff on full-day work both halves."}


async def scheme_collection_data(spec: Dict[str, Any], allowed, now) -> Dict[str, Any]:
    from routes.scheme_auto_reminders import collection_month, latest_upload
    today = now.date()
    m = spec.get("month") if isinstance(spec.get("month"), int) and 1 <= spec["month"] <= 12 else today.month
    y = spec.get("year") if isinstance(spec.get("year"), int) and 2000 < spec["year"] < 2100 else today.year
    stores, err = await _stores(spec, allowed)
    if err:
        return {"intent": "scheme_collection", "error": err}
    up = await latest_upload() or {}
    as_of: Optional[date] = None
    if (y, m) >= (today.year, today.month):  # the running month: only instalments whose due date has passed by the report date
        try:
            as_of = date.fromisoformat(str(up.get("report_as_of") or today.isoformat())[:10])
        except ValueError:
            as_of = today
    data = await collection_month(y, m, set(stores), as_of=as_of)
    return {"intent": "scheme_collection", **data, "report_as_of": up.get("report_as_of"),
            "note": "due_n / due_aed = instalments that fell due in the month (running Active / Overdue / Completed schemes); paid = already paid in the latest Installment Report; "
                    "new_n = schemes joined in the month (their first instalment is paid at joining). Closed / Fund Transfer / Withdrawn / Pending schemes are not counted."
                    + (" Running month: only due dates up to the report date are counted." if as_of else "")}
