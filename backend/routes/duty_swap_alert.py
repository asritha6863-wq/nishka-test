# ruff: noqa: E501
"""pt.637 — monthly note naming the staff who swapped duty 3 or more times (approved swaps) in the month before. Goes out on the
1st at 10:00 UAE (made up until the 3rd if the server was down): store managers and Store Directors for their own store(s), HR
for every store. App note + WhatsApp + e-mail, once per person per month; nothing when nobody reached 3. Runs from the server's
own clock (routes/scheduled_jobs.scheduler_loop), claimed once per month so two servers never double-send."""
import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from database import db
from routes import duty_roster as DR

logger = logging.getLogger(__name__)
UAE = timedelta(hours=4)
SEND_AT, LAST_DAY = (10, 0), 3
JOB, LABEL, SENT, KIND = "duty-swap-frequent", "Frequent duty swappers of last month → store managers, Store Directors, HR", "duty_swap_monthly_notes", "duty_swap_frequent"
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
DIRECTOR_ROLES = ("director", "cluster_director", "zonal_director")
_done_month = ""
_indexed = False


def month_name(m: str) -> str:
    return f"{MONTHS[int(m[5:7]) - 1]} {m[:4]}"


def due_month(uae: datetime) -> Optional[str]:
    """The month to report at this UAE time: last month, from the 1st 10:00 until the end of the 3rd — otherwise nothing."""
    if uae.day > LAST_DAY or (uae.day == 1 and (uae.hour, uae.minute) < SEND_AT):
        return None
    return (uae.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")


async def frequent_by_store(month: str, test_only: bool = False) -> Dict[str, List[dict]]:
    """store → the people with 3 or more approved swaps there in `month` (most swaps first). QA test swaps only ever count for QA runs."""
    qa = await db.users.distinct("employee_id", {"is_test_account": True})
    rows = await db[DR.SWAPS].find({"my_date": {"$gte": f"{month}-01", "$lte": f"{month}-31"}, "status": "approved", "requester": {"$in" if test_only else "$nin": qa}},
                                   {"_id": 0, "before": 0, "after": 0, "trail": 0}).to_list(5000)
    stores: Dict[str, List[dict]] = {}
    for sw in rows:
        stores.setdefault(sw["branch"], []).append(sw)
    out = {b: [p for p in DR.swap_people(rs) if p["frequent"]] for b, rs in stores.items()}
    return {b: out[b] for b in sorted(out) if out[b]}


async def recipients(stores: List[str], test_only: bool = False) -> Dict[str, List[str]]:
    """person → the stores their note covers: a store's manager(s) and Store Director(s) that store, HR every store."""
    s = await DR.get_settings()
    base = {"is_active": {"$ne": False}, "status": {"$ne": "inactive"}, "is_test_account": True if test_only else {"$ne": True}}
    people = {u["employee_id"]: u async for u in db.users.find(base, {"_id": 0, "employee_id": 1, "role": 1, "designation": 1, "portal_access": 1})}
    hr = {e for e, u in people.items() if (u.get("role") or "").lower() in (("hr", "superadmin") if test_only else ("hr",))}
    if not test_only:
        hr |= {e for e in (s.get("hr_approvers") or []) if e in people}
    cand = {e for e, u in people.items() if (u.get("designation") or "").upper() in DR.MAKER_DESIGNATIONS + DR.APPROVER_DESIGNATIONS
            or (u.get("role") or "").lower() in DIRECTOR_ROLES or "duty-roster" in [str(x) for x in (u.get("portal_access") or [])]}
    for r in (s.get("store_roles") or {}).values():
        cand |= set(r.get("makers") or []) | set(r.get("approvers") or [])
    for m in (await DR._branch_masters()).values():
        cand |= {m["manager_id"], m["director_id"]}
    out: Dict[str, List[str]] = {}
    for eid in sorted((cand & set(people)) - hr):
        try:
            r = await DR.role_of(eid)
        except HTTPException:
            continue
        mine = sorted((set(r["maker_stores"]) | set(r["approver_stores"])) & set(stores))
        if mine and not r["view_all"]:
            out[eid] = mine
    for eid in sorted(hr):
        out[eid] = sorted(stores)
    return out


def _names(ps: List[dict]) -> str:
    return ", ".join(f"{p['name']} ({p['swaps']} swaps)" for p in ps)


def note_text(month: str, by_store: Dict[str, List[dict]]) -> str:
    n = sum(len(v) for v in by_store.values())
    if len(by_store) == 1:
        b, ps = next(iter(by_store.items()))
        body = f"{n} {'person' if n == 1 else 'people'} at {b} swapped duty {DR.FREQUENT_SWAPS} or more times: {_names(ps)}."
    else:
        body = f"{n} people swapped duty {DR.FREQUENT_SWAPS} or more times — " + "; ".join(f"{b}: {_names(ps)}" for b, ps in by_store.items()) + "."
    return f"In {month_name(month)}, {body} Details: Duty Roster → Swap summary."


def note_mail(first: str, month: str, by_store: Dict[str, List[dict]]) -> str:
    e = html.escape
    td = "padding:7px 10px;font-size:13px;color:#374151;border-bottom:1px solid #F3F4F6"
    blocks = "".join(
        f"<p style='margin:14px 0 6px;font-weight:700;color:#111827'>{e(b)}</p><table style='width:100%;border-collapse:collapse'>"
        + "".join(f"<tr><td style='{td}'><b>{e(p['name'])}</b> <span style='color:#9CA3AF;font-size:12px'>{e(p['employee_id'])}</span></td>"
                  f"<td style='{td};color:#B91C1C;font-weight:700;text-align:right'>{p['swaps']} swaps</td></tr>" for p in ps) + "</table>" for b, ps in by_store.items())
    return ("<div style='font-family:Arial,Helvetica,sans-serif;max-width:620px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
            f"<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · FREQUENT DUTY SWAPS · {e(month_name(month).upper())}</div>"
            f"<div style='padding:18px;color:#374151;font-size:14px'><p style='margin:0'>Hi {e(first)}, these people swapped duty {DR.FREQUENT_SWAPS} or more times in {e(month_name(month))} "
            f"(approved swaps, counted for both people of a swap):</p>{blocks}"
            "<p style='margin:14px 0 0;color:#6B7280;font-size:12.5px'>Every swap of the month is in Duty Roster → Swap summary (app and admin portal).</p></div></div>")


async def _send(eid: str, title: str, month: str, mine: Dict[str, List[dict]], wa_on: bool) -> List[str]:
    from helpers.notifications import create_notification
    from helpers.security_alerts import login_alert_email
    from routes.otp_auth import _choose_otp_mobile
    u, text = await DR._user(eid), note_text(month, mine)
    await create_notification(title, text, KIND, recipient_employee_id=eid, reference_type="duty_roster")
    how = ["app"]
    if wa_on and _choose_otp_mobile(u)[0]:
        await DR._wa(eid, f"{title} — {text}", KIND)
        how.append("whatsapp")
    email = login_alert_email(u)[0]
    if email:
        try:
            from routes.email_service import send_email
            res = await send_email([email], f"[Nishka One] {title}", note_mail((u.get("name") or "").split(" ")[0].title() or "there", month, mine))
            if res.get("success") or res.get("suppressed"):
                how.append("email")
        except Exception as e:  # noqa: BLE001
            logger.warning("[duty-swap-alert] e-mail to %s failed: %s", eid, e)
    return how


async def send_frequent_notes(month: str, test_only: bool = False) -> dict:
    """One note per manager / Store Director / HR person for `month` (YYYY-MM). `test_only` = QA test accounts and QA swaps only."""
    global _indexed
    by_store = await frequent_by_store(month, test_only)
    if not by_store:
        return {"month": month, "people": 0, "notes": [], "skipped": f"nobody swapped {DR.FREQUENT_SWAPS} or more times"}
    if not _indexed:
        await db[SENT].create_index("key", unique=True)
        _indexed = True
    who = await recipients(list(by_store), test_only)
    wa_on = bool((await DR.get_settings()).get("notify_whatsapp", True))
    title, notes = f"Frequent duty swaps — {month_name(month)}", []
    for eid, stores in who.items():
        mine = {b: by_store[b] for b in stores if b in by_store}
        if not mine:
            continue
        key = f"{eid}:{month}"
        try:
            await db[SENT].insert_one({"key": key, "employee_id": eid, "month": month, "stores": list(mine), "at": datetime.now(timezone.utc).isoformat()})
        except DuplicateKeyError:
            continue
        how = await _send(eid, title, month, mine, wa_on)
        await db[SENT].update_one({"key": key}, {"$set": {"channels": how}})
        notes.append({"employee_id": eid, "stores": list(mine), "channels": how})
    return {"month": month, "people": sum(len(v) for v in by_store.values()), "notes": notes}


async def tick(now: Optional[datetime] = None) -> Optional[dict]:
    """Every minute from the server's own clock: once per month, on the 1st at 10:00 UAE (until the 3rd after a stop)."""
    global _done_month
    month = due_month((now or datetime.now(timezone.utc)) + UAE)
    if not month or _done_month == month:
        return None
    from routes import scheduled_jobs as SJ
    await SJ._ensure_index()
    _done_month = month
    try:
        await db[SJ.RUNS].insert_one({"key": f"{JOB}:{month}", "job": JOB, "label": LABEL, "mode": "live", "by": "scheduler", "started_at": datetime.now(timezone.utc).isoformat()})
    except DuplicateKeyError:
        return None
    res, err = None, None
    try:
        res = await send_frequent_notes(month)
    except Exception as e:  # noqa: BLE001
        logger.exception("[duty-swap-alert] failed: %s", e)
        err = str(e)[:300]
    await db[SJ.RUNS].update_one({"key": f"{JOB}:{month}"}, {"$set": {"finished_at": datetime.now(timezone.utc).isoformat(), "result": res, "error": err}})
    logger.info("[duty-swap-alert] %s → %s", month, err or len((res or {}).get("notes") or []))
    return res
