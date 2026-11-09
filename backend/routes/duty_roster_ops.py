"""pt.485 — Duty roster: HR / owner NUDGE a store whose week is not planned, and the Monday-morning status DIGEST to HR."""
import asyncio
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from database import db
from helpers.branch_scope import normalize_branch
from routes.duty_roster import (OWNER_IDS, ROSTERS, SETTINGS, _all_stores, _notify, _store_makers, _uae_today, _user, get_settings, role_of)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/duty-roster", tags=["duty-roster-ops"])

NUDGES = "duty_roster_nudges"
DIGEST_LOG = "duty_roster_digest_log"
STATE_LABEL = {"published": "Published", "pending": "Waiting for Store Director approval", "draft": "Draft — not sent yet", "none": "Not planned"}


def _week_of(d: date) -> tuple:
    mon = d - timedelta(days=d.weekday())
    return mon, mon + timedelta(days=6)


def _dm(s: str) -> str:
    return f"{s[8:10]}/{s[5:7]}"


async def week_status(branch: str, monday: str, sunday: str) -> dict:
    rows = await db[ROSTERS].find({"branch": branch, "date_from": {"$lte": sunday}, "date_to": {"$gte": monday}},
                                  {"_id": 0, "roster_id": 1, "status": 1, "revision_status": 1, "created_by_name": 1, "created_by": 1, "date_from": 1, "date_to": 1}).to_list(20)
    for state, st in (("published", "published"), ("pending", "pending_director"), ("draft", "draft")):
        hit = [r for r in rows if r.get("status") == st]
        if hit:
            return {"state": state, "roster": hit[0]}
    return {"state": "none", "roster": None}


async def _hr_or_owner(employee_id: str) -> dict:
    r = await role_of(employee_id)
    if not (r.get("is_owner") or r.get("is_hr")):
        raise HTTPException(status_code=403, detail="HR / owner only")
    return r


# ───────────────────────── nudge ─────────────────────────
class NudgeBody(BaseModel):
    branch: str
    week_start: Optional[str] = None
    force: bool = False


@router.get("/nudge/today")
async def nudges_today(employee_id: str = Query(...)):
    await _hr_or_owner(employee_id)
    today = _uae_today().isoformat()
    out: Dict[str, dict] = {}
    async for n in db[NUDGES].find({"date": today}, {"_id": 0}).sort("at", 1):
        out[n["branch"]] = n
    return out


@router.post("/nudge")
async def nudge_store(body: NudgeBody, employee_id: str = Query(...)):
    """HR / owner → WhatsApp + bell to the store's managers (or its approvers when the week is waiting for approval)."""
    await _hr_or_owner(employee_id)
    branch = normalize_branch(body.branch) or (body.branch or "").upper()
    today = _uae_today()
    monday, sunday = _week_of(date.fromisoformat(body.week_start) if body.week_start else today)
    st = await week_status(branch, monday.isoformat(), sunday.isoformat())
    if st["state"] == "published":
        raise HTTPException(status_code=400, detail=f"{branch} already has a published roster for {_dm(monday.isoformat())}–{_dm(sunday.isoformat())}")
    last = await db[NUDGES].find_one({"branch": branch, "date": today.isoformat()}, {"_id": 0}, sort=[("at", -1)])
    if last and not body.force:
        return {"already": True, "last": last, "state": st["state"]}
    s = await get_settings()
    if st["state"] == "pending":
        ids = [str(x) for x in ((s.get("store_roles") or {}).get(branch, {}).get("approvers") or [])] or await _store_makers(branch, s)
    else:
        ids = await _store_makers(branch, s)
    if not ids:
        raise HTTPException(status_code=404, detail=f"No store manager is set up for {branch} — add one under Duty Roster settings → store roles")
    actor = await _user(employee_id) or {}
    who = actor.get("name") or employee_id
    if actor.get("is_test_account"):   # QA actors only ever reach QA accounts
        ids = [i for i in ids if ((await _user(i)) or {}).get("is_test_account")]
        if not ids:
            raise HTTPException(status_code=404, detail=f"No QA store manager for {branch} (test actors only nudge test accounts)")
    wk = f"{_dm(monday.isoformat())}–{_dm(sunday.isoformat())}"
    body_txt = {"none": f"The duty roster for {branch} for the week {wk} is not planned yet. Please plan it and send it for approval in Nishka One → Duty Roster today.",
                "draft": f"The duty roster for {branch} for the week {wk} is still a draft. Please finish it and send it for approval in Nishka One → Duty Roster today.",
                "pending": f"The duty roster for {branch} for the week {wk} is waiting for your approval in Nishka One → Duty Roster. Please review it today so the team knows their shifts."}[st["state"]]
    to = []
    for eid in ids:
        u = await _user(eid)
        if not u or u.get("is_active") is False:
            continue
        await _notify(eid, "Duty roster needed", f"{body_txt} — {who}", "duty_roster_nudge")
        to.append({"employee_id": eid, "name": u.get("name")})
    doc = {"nudge_id": str(uuid.uuid4()), "branch": branch, "date": today.isoformat(), "week_start": monday.isoformat(), "state": st["state"],
           "by": employee_id, "by_name": who, "to": to, "at": datetime.now(timezone.utc).isoformat()}
    await db[NUDGES].insert_one(doc)
    doc.pop("_id", None)
    return {"sent": len(to), "to": to, "state": st["state"], "week": wk, "nudge": doc}


# ───────────────────────── Monday digest ─────────────────────────
async def digest_rows(s: Optional[dict] = None, for_day: Optional[date] = None) -> dict:
    s = s or await get_settings()
    monday, sunday = _week_of(for_day or _uae_today())
    stores = await _all_stores(s)
    groups: Dict[str, List[dict]] = {"published": [], "pending": [], "draft": [], "none": []}
    for b in stores:
        st = await week_status(b, monday.isoformat(), sunday.isoformat())
        r = st["roster"] or {}
        groups[st["state"]].append({"branch": b, "by": r.get("created_by_name"), "roster_id": r.get("roster_id")})
    return {"week": f"{_dm(monday.isoformat())}–{_dm(sunday.isoformat())}", "monday": monday.isoformat(), "sunday": sunday.isoformat(), "stores": len(stores), "groups": groups}


def digest_text(d: dict, first: str) -> tuple:
    g = d["groups"]
    title = f"Duty roster — week {d['week']}"
    parts = [f"Hi {first}. {title}: {len(g['published'])} of {d['stores']} stores published."]
    if g["published"]:
        parts.append("✅ Published: " + ", ".join(x["branch"] for x in g["published"]))
    if g["pending"]:
        parts.append("⏳ Waiting for approval: " + ", ".join(x["branch"] for x in g["pending"]))
    if g["draft"]:
        parts.append("✏️ Draft, not sent: " + ", ".join(f"{x['branch']}" + (f" ({x['by']})" if x.get("by") else "") for x in g["draft"]))
    if g["none"]:
        parts.append("❌ Not planned: " + ", ".join(x["branch"] for x in g["none"]))
    if g["pending"] or g["draft"] or g["none"]:
        parts.append("Open Nishka One → Duty Roster → All stores to nudge a store.")
    return title, "\n".join(parts)


async def _digest_recipients(s: dict) -> List[dict]:
    ids = {str(x) for x in (s.get("hr_approvers") or [])} | (OWNER_IDS - {"superadmin"})
    async for u in db.users.find({"role": "hr", "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1}):
        ids.add(str(u["employee_id"]))
    out = []
    for eid in sorted(ids):
        u = await _user(eid)
        if u and u.get("is_active") is not False:
            out.append(u)
    return out


async def run_roster_digest(force: bool = False, dry_run: bool = False, requested_by: str = "", only_employee_id: str = "") -> dict:
    from routes.otp_auth import _choose_otp_mobile
    from routes.whatsapp_service import send_whatsapp_text
    from helpers.notifications import create_notification
    s = await get_settings()
    cfg = s.get("digest") or {}
    now_uae = datetime.now(timezone.utc) + timedelta(hours=4)
    week_key = f"{now_uae.isocalendar()[0]}-W{now_uae.isocalendar()[1]:02d}"
    if not force:
        if not cfg.get("enabled", True):
            return {"skipped": True, "reason": "disabled"}
        if now_uae.weekday() != 0 or (now_uae.hour, now_uae.minute) < (int(cfg.get("hour_uae") or 9), int(cfg.get("minute_uae") or 0)):
            return {"skipped": True, "reason": "not Monday digest time"}
        if (cfg.get("last_sent") or {}).get("week") == week_key:
            return {"skipped": True, "reason": "already sent this week"}
    people = await _digest_recipients(s)
    if only_employee_id:
        people = [p for p in people if str(p["employee_id"]) == str(only_employee_id)] or [u for u in [await _user(only_employee_id)] if u]
    data = await digest_rows(s)
    if dry_run:
        _t, txt = digest_text(data, "there")
        return {"dry_run": True, "week": week_key, **data, "text": txt, "would_notify": [{"employee_id": p["employee_id"], "name": p.get("name"), "has_mobile": bool(_choose_otp_mobile(p)[0])} for p in people]}
    sent = []
    for p in people:
        first = (p.get("name") or "").split()[0].title() or "there"
        title, txt = digest_text(data, first)
        try:
            await create_notification(title, txt.split("\n", 1)[1] if "\n" in txt else txt, "duty_roster_digest", recipient_employee_id=str(p["employee_id"]), reference_type="duty_roster")
        except Exception as e:  # noqa: BLE001
            logger.warning("[roster-digest] bell to %s failed: %s", p.get("employee_id"), e)
        mob, _ch = _choose_otp_mobile(p)
        if mob and not p.get("is_test_account"):
            try:
                await send_whatsapp_text(mob, txt, context={"module": "duty_roster", "kind": "roster_digest", "employee_id": str(p["employee_id"])})
                sent.append({"employee_id": p["employee_id"], "name": p.get("name")})
            except Exception as e:  # noqa: BLE001
                logger.warning("[roster-digest] WhatsApp to %s failed: %s", p.get("employee_id"), e)
    await db[DIGEST_LOG].insert_one({"log_id": str(uuid.uuid4()), "week": week_key, "at": datetime.now(timezone.utc).isoformat(), "by": requested_by or "scheduler", "forced": force,
                                     "only": only_employee_id or None, "groups": {k: [x["branch"] for x in v] for k, v in data["groups"].items()}, "sent": sent})
    if not only_employee_id:
        await db[SETTINGS].update_one({"_id": "settings"}, {"$set": {"digest.last_sent": {"week": week_key, "at": datetime.now(timezone.utc).isoformat(), "by": requested_by or "scheduler", "count": len(sent)}}}, upsert=True)
    return {"sent": len(sent), "week": week_key, **data, "recipients": sent}


_task = None


async def _loop():
    logger.info("[roster-digest] Monday roster digest scheduler started")
    await asyncio.sleep(180)
    while True:
        try:
            res = await run_roster_digest()
            if res.get("sent") is not None and not res.get("skipped"):
                logger.info("[roster-digest] sent to %s", res["sent"])
        except Exception as e:  # noqa: BLE001
            logger.error("[roster-digest] loop error: %s", e)
        await asyncio.sleep(300)


def start_roster_digest_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())


@router.get("/digest/status")
async def digest_status(employee_id: str = Query(...)):
    await _hr_or_owner(employee_id)
    s = await get_settings()
    cfg = s.get("digest") or {}
    people = await _digest_recipients(s)
    last = await db[DIGEST_LOG].find_one({}, {"_id": 0, "week": 1, "at": 1, "by": 1, "forced": 1, "sent": 1}, sort=[("at", -1)])
    return {"config": {"enabled": cfg.get("enabled", True), "hour_uae": int(cfg.get("hour_uae") or 9), "minute_uae": int(cfg.get("minute_uae") or 0), "last_sent": cfg.get("last_sent")},
            "recipients": [{"employee_id": p["employee_id"], "name": p.get("name"), "role": p.get("role")} for p in people], "last_log": last}


@router.post("/digest/run")
async def digest_run(employee_id: str = Query(...), dry_run: bool = Query(True), only_me: bool = Query(False)):
    """dry_run → preview text + recipients; only_me → send this week's digest to the caller now (test)."""
    await _hr_or_owner(employee_id)
    return await run_roster_digest(force=True, dry_run=dry_run, requested_by=employee_id, only_employee_id=employee_id if only_me else "")
