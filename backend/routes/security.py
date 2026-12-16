"""Security — screenshot-attempt detection & logging (pt.150).

Web/OS screenshots (PrintScreen, phone screenshots, Snipping Tool) cannot be
truly blocked by a browser. This module records the attempts the client CAN
detect (PrintScreen, print/save shortcuts, right-click/copy, and — on native
mobile via expo-screen-capture — real screenshot events) so admins get a log +
notification, and exposes an admin toggle to turn the protection on/off.
"""
from fastapi import APIRouter, HTTPException, Query, Request, Body
from datetime import datetime, timezone, timedelta
from typing import Optional
import asyncio
import re
import uuid
from database import db
from helpers.notifications import create_notification
from helpers.privacy import can_view_security_today, has_full_security_log, scoped_branches

router = APIRouter(prefix="/api/security", tags=["Security"])

EVENTS_COL = "security_events"
SETTINGS_COL = "settings"
_CFG_KEY = "screenshot_protection"


async def _security_alert_emails() -> list:
    """pt.203 — recipients for screenshot/security (spike + repeat-offender)
    alerts: the shared oversight list MINUS anyone the admin has muted from
    security alerts (Email Settings → security_mute_ids). They still get CRM
    oversight; they just stop getting the screenshot emails."""
    from routes.crm_wishing_report_scheduler import _oversight_emails
    from helpers.email_settings import get_security_mute_ids, official_email
    base = await _oversight_emails()
    mute_ids = await get_security_mute_ids()
    if not mute_ids:
        return base
    muted_emails = set()
    async for u in db.users.find({"employee_id": {"$in": mute_ids}},
                                 {"_id": 0, "work_email": 1, "email": 1}):
        em = official_email(u)
        if em:
            muted_emails.add(em.lower())
    return [e for e in base if (e or "").lower() not in muted_emails]



def _now_iso():
    return (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat()


async def _is_admin(employee_id: str) -> bool:
    if not employee_id:
        return False
    u = await db["users"].find_one({"employee_id": str(employee_id)}, {"_id": 0, "is_admin": 1, "role": 1})
    return bool(u and (u.get("is_admin") or str(u.get("role", "")).lower() in ("superadmin", "admin")))


async def _can_view_security(employee_id: str) -> bool:
    """Admins AND senior/director roles may review the Security Log (screenshot
    attempts). Changing the protection config stays admin-only (_is_admin)."""
    if not employee_id:
        return False
    u = await db["users"].find_one({"employee_id": str(employee_id)}, {"_id": 0, "is_admin": 1, "role": 1})
    if not u:
        return False
    role = str(u.get("role", "")).lower()
    return bool(u.get("is_admin") or role in (
        "superadmin", "admin", "coo", "hr", "chairman", "md",
        "director", "cluster_director", "zonal_director",
    ))


async def _scope_ids(employee_id: str) -> Optional[list]:
    """pt.288 — None → whole company (SuperAdmin, 007, JIJI, Chairman, MD).
    Otherwise the staff ids of the viewer's own store(s) — a store head only
    reviews his own team. No store → only himself."""
    u = await db["users"].find_one(
        {"employee_id": str(employee_id)},
        {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1, "assigned_branches": 1},
    )
    if not u:
        return []
    if has_full_security_log(u):
        return None
    branches = scoped_branches(u)
    if not branches:
        return [str(employee_id)]
    ids = {str(employee_id)}
    async for x in db["users"].find(
        {"$or": [{"branch_id": {"$in": branches}}, {"branch": {"$in": branches}}, {"store": {"$in": branches}}]},
        {"_id": 0, "employee_id": 1},
    ):
        if x.get("employee_id"):
            ids.add(x["employee_id"])
    return sorted(ids)


def _in_scope(rows: list, scope: Optional[list], key: str = "employee_id") -> list:
    if scope is None:
        return rows
    allowed = set(scope)
    return [r for r in rows if r.get(key) in allowed]


import os as _os


def _protection_on() -> bool:
    """Screenshot blocking, detection alerts and the on-screen watermark are OFF by default.
    Set SCREENSHOT_PROTECTION=1 on the backend to bring them back (the admin settings below then apply again)."""
    return (_os.environ.get("SCREENSHOT_PROTECTION") or "").strip().lower() in ("1", "true", "yes", "on")


def _cfg_out(doc: dict) -> dict:
    on = _protection_on()
    return {
        "screenshot_protection_enabled": on and bool(doc.get("enabled", True)),
        "blur_on_detect": on and bool(doc.get("blur_on_detect", True)),
        "watermark": on and bool(doc.get("watermark", True)),
        "watermark_opacity": float(doc.get("watermark_opacity", 0.11)),
        "repeat_offender_threshold": int(doc.get("repeat_offender_threshold", 3)),
        "repeat_offender_window_days": int(doc.get("repeat_offender_window_days", 7)),
        "spike_alert_enabled": bool(doc.get("spike_alert_enabled", True)),
        "spike_min_attempts": int(doc.get("spike_min_attempts", 5)),
        "spike_multiplier": float(doc.get("spike_multiplier", 3)),
    }


@router.get("/config")
async def get_security_config():
    """Client-side protection settings: on/off, blur, watermark + strength, and
    the repeat-offender alert threshold/window."""
    doc = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    return _cfg_out(doc)


@router.put("/config")
async def set_security_config(data: dict):
    if not await _is_admin(str(data.get("employee_id") or "")):
        raise HTTPException(status_code=403, detail="Only admins can change security settings")
    upd = {"key": _CFG_KEY, "updated_at": _now_iso()}
    for k in ("enabled", "blur_on_detect", "watermark"):
        if k in data:
            upd[k] = bool(data[k])
    if "watermark_opacity" in data:
        try:
            upd["watermark_opacity"] = max(0.03, min(0.4, round(float(data["watermark_opacity"]), 3)))
        except (TypeError, ValueError):
            pass
    if "repeat_offender_threshold" in data:
        try:
            upd["repeat_offender_threshold"] = max(1, min(50, int(data["repeat_offender_threshold"])))
        except (TypeError, ValueError):
            pass
    if "repeat_offender_window_days" in data:
        try:
            upd["repeat_offender_window_days"] = max(1, min(90, int(data["repeat_offender_window_days"])))
        except (TypeError, ValueError):
            pass
    if "spike_alert_enabled" in data:
        upd["spike_alert_enabled"] = bool(data["spike_alert_enabled"])
    if "spike_min_attempts" in data:
        try:
            upd["spike_min_attempts"] = max(1, min(500, int(data["spike_min_attempts"])))
        except (TypeError, ValueError):
            pass
    if "spike_multiplier" in data:
        try:
            upd["spike_multiplier"] = max(1.5, min(50.0, round(float(data["spike_multiplier"]), 2)))
        except (TypeError, ValueError):
            pass
    await db[SETTINGS_COL].update_one({"key": _CFG_KEY}, {"$set": upd}, upsert=True)
    doc = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    return {"success": True, **_cfg_out(doc)}


@router.post("/screenshot-attempt")
async def log_screenshot_attempt(data: dict, request: Request):
    """Record a detected screenshot / capture attempt from the client."""
    eid = str(data.get("employee_id") or "")
    name = str(data.get("name") or "")
    if not name and eid:
        u = await db["users"].find_one({"employee_id": eid}, {"_id": 0, "name": 1}) or {}
        name = u.get("name") or eid
    ev = {
        "type": "screenshot_attempt",
        "employee_id": eid,
        "name": name or "Unknown",
        "method": str(data.get("method") or "unknown")[:60],   # printscreen / print / copy / native / etc.
        "page": str(data.get("page") or "")[:200],
        "platform": str(data.get("platform") or "")[:40],       # web / ios / android
        "user_agent": (request.headers.get("user-agent") or "")[:300],
        "ip": (request.client.host if request.client else ""),
        "at": _now_iso(),
    }
    await db[EVENTS_COL].insert_one(ev)
    ev.pop("_id", None)
    if eid:
        try:
            if ev["method"] != "possible-capture":
                await _check_repeat_offender(eid, ev["name"])
            await _check_spike(eid)
        except Exception:
            pass
    return {"logged": True}


async def _check_repeat_offender(eid: str, name: str):
    """If a person crosses the configured screenshot-attempt threshold within the
    window, record a repeat_offender_alert (once/day per person) and email
    oversight. 'possible-capture' (focus-loss) events are NOT counted — only real
    detected attempts. Email is suppressed in the SAFETY_MODE preview."""
    cfg = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    threshold = int(cfg.get("repeat_offender_threshold", 3))
    window_days = int(cfg.get("repeat_offender_window_days", 7))
    since = (datetime.now(timezone.utc) + timedelta(hours=4) - timedelta(days=window_days)).isoformat()
    count = await db[EVENTS_COL].count_documents({
        "type": "screenshot_attempt", "employee_id": eid,
        "method": {"$ne": "possible-capture"}, "at": {"$gte": since},
    })
    if count < threshold:
        return
    day_key = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%d")
    if await db[EVENTS_COL].find_one({"type": "repeat_offender_alert", "employee_id": eid, "day_key": day_key}):
        return  # already alerted for this person today
    await db[EVENTS_COL].insert_one({
        "type": "repeat_offender_alert", "employee_id": eid, "name": name or eid,
        "count": count, "window_days": window_days, "threshold": threshold,
        "day_key": day_key, "at": _now_iso(),
    })
    try:
        from routes.crm_wishing_report_scheduler import _oversight_emails
        from routes.email_service import send_email
        emails = await _security_alert_emails()
        if emails:
            subj = f"[Nishka] Security alert \u2014 {name} ({eid}) hit {count} screenshot attempts"
            html = (
                "<div style='font-family:Arial,sans-serif;color:#1F2937'>"
                "<h2 style='color:#B91C1C'>Repeat screenshot attempts</h2>"
                f"<p><b>{name}</b> (ID {eid}) has <b>{count}</b> detected screenshot / capture attempts "
                f"in the last {window_days} day(s), crossing the alert threshold of {threshold}.</p>"
                "<p>Open the <b>Security Log</b> in the admin portal to review the attempts.</p></div>"
            )
            await send_email(emails, subj, html)
    except Exception:
        pass


@router.get("/repeat-offenders")
async def repeat_offenders(employee_id: str = Query(...)):
    """Admins + directors — staff who crossed the screenshot-attempt threshold in
    the window (drives the Security Log 'repeat offenders' banner)."""
    if not await _can_view_security(employee_id):
        raise HTTPException(status_code=403, detail="Only admins and directors can view security events")
    scope = await _scope_ids(employee_id)
    cfg = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    threshold = int(cfg.get("repeat_offender_threshold", 3))
    window_days = int(cfg.get("repeat_offender_window_days", 7))
    since = (datetime.now(timezone.utc) + timedelta(hours=4) - timedelta(days=window_days)).isoformat()
    _eid_match = {"$nin": ["", None]} if scope is None else {"$in": scope}
    pipeline = [
        {"$match": {"type": "screenshot_attempt", "method": {"$ne": "possible-capture"},
                    "at": {"$gte": since}, "employee_id": _eid_match}},
        {"$group": {"_id": "$employee_id", "name": {"$first": "$name"},
                    "count": {"$sum": 1}, "last_at": {"$max": "$at"}}},
        {"$match": {"count": {"$gte": threshold}}},
        {"$sort": {"count": -1}},
        {"$limit": 200},
    ]
    rows = await db[EVENTS_COL].aggregate(pipeline).to_list(200)
    return {
        "offenders": [{"employee_id": r["_id"], "name": r.get("name"), "count": r["count"], "last_at": r.get("last_at")} for r in rows],
        "threshold": threshold, "window_days": window_days,
    }


async def _attempts_by_branch_week(weeks: int):
    """Bucket screenshot_attempt events into per-store weekly counts (store is
    resolved from the attempter's user record). Shared by the trends chart and
    the spike detector."""
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    today = now.date()
    start_iso = (now - timedelta(days=weeks * 7)).isoformat()
    events = await db[EVENTS_COL].find(
        {"type": "screenshot_attempt", "method": {"$ne": "possible-capture"}, "at": {"$gte": start_iso}},
        {"_id": 0, "employee_id": 1, "at": 1},
    ).to_list(50000)
    eids = list({e.get("employee_id") for e in events if e.get("employee_id")})
    branch_map = {}
    if eids:
        async for u in db["users"].find(
            {"employee_id": {"$in": eids}},
            {"_id": 0, "employee_id": 1, "branch_id": 1, "branch": 1, "store": 1},
        ):
            branch_map[u["employee_id"]] = u.get("branch_id") or u.get("branch") or u.get("store") or "Unassigned"
    counts, week_totals = {}, [0] * weeks
    for e in events:
        try:
            ed = datetime.fromisoformat(e.get("at")).date()
        except (TypeError, ValueError):
            continue
        wfn = max(0, (today - ed).days) // 7
        if wfn >= weeks:
            continue
        idx = (weeks - 1) - wfn
        br = branch_map.get(e.get("employee_id")) or "Unassigned"
        counts.setdefault(br, [0] * weeks)
        counts[br][idx] += 1
        week_totals[idx] += 1
    labels = [(today - timedelta(days=(((weeks - 1) - i) * 7 + 6))).strftime("%d/%m") for i in range(weeks)]
    return labels, counts, week_totals


def _spikes_from(counts: dict, min_attempts: int, multiplier: float, weeks: int):
    """A store spikes when THIS week's count clears an absolute floor AND is
    >= multiplier x its prior-weeks average."""
    spikes = []
    for br, wk in counts.items():
        if br == "Unassigned":
            continue
        current = wk[-1]
        prior = wk[:-1]
        baseline = (sum(prior) / len(prior)) if prior else 0
        if current >= min_attempts and current >= multiplier * max(baseline, 1):
            spikes.append({"branch": br, "current": current, "baseline": round(baseline, 1)})
    spikes.sort(key=lambda x: -x["current"])
    return spikes


async def _check_spike(eid: str):
    """On a new attempt, if the attempter's store just spiked, alert oversight
    (once/day per store) and record a spike_alert event."""
    cfg = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    if not cfg.get("spike_alert_enabled", True):
        return
    u = await db["users"].find_one({"employee_id": eid}, {"_id": 0, "branch_id": 1, "branch": 1, "store": 1})
    branch = (u or {}).get("branch_id") or (u or {}).get("branch") or (u or {}).get("store")
    if not branch:
        return
    weeks = 6
    _labels, counts, _wt = await _attempts_by_branch_week(weeks)
    spikes = _spikes_from(counts, int(cfg.get("spike_min_attempts", 5)), float(cfg.get("spike_multiplier", 3)), weeks)
    sp = next((s for s in spikes if s["branch"] == branch), None)
    if not sp:
        return
    day_key = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%d")
    if await db[EVENTS_COL].find_one({"type": "spike_alert", "branch": branch, "day_key": day_key}):
        return
    await db[EVENTS_COL].insert_one({
        "type": "spike_alert", "branch": branch, "current": sp["current"],
        "baseline": sp["baseline"], "day_key": day_key, "at": _now_iso(),
    })
    try:
        from routes.crm_wishing_report_scheduler import _oversight_emails
        from routes.email_service import send_email
        emails = await _security_alert_emails()
        if emails:
            subj = f"[Nishka] Security spike \u2014 {branch}: {sp['current']} capture attempts this week"
            html = (
                "<div style='font-family:Arial,sans-serif;color:#1F2937'>"
                "<h2 style='color:#B91C1C'>Screenshot activity spike</h2>"
                f"<p><b>{branch}</b> has <b>{sp['current']}</b> screenshot / capture attempts this week, "
                f"vs a baseline of ~{sp['baseline']}/week \u2014 a sharp jump.</p>"
                "<p>Open the <b>Security Log \u2192 Attempt Trends</b> in the admin portal to investigate.</p></div>"
            )
            await send_email(emails, subj, html)
    except Exception:
        pass


@router.get("/attempt-trends")
async def attempt_trends(employee_id: str = Query(...), weeks: int = Query(6)):
    """Admins + directors — weekly screenshot/capture attempt counts by store +
    the stores currently spiking (for the trend chart + spike banner)."""
    if not await _can_view_security(employee_id):
        raise HTTPException(status_code=403, detail="Only admins and directors can view security events")
    weeks = max(1, min(12, int(weeks or 6)))
    labels, counts, week_totals = await _attempts_by_branch_week(weeks)
    scope = await _scope_ids(employee_id)
    if scope is not None:
        # Store heads see their own store(s) only — totals re-summed from the kept stores.
        _viewer = await db["users"].find_one({"employee_id": str(employee_id)}, {"_id": 0, "branch_id": 1, "assigned_branches": 1})
        _mine = set(scoped_branches(_viewer))
        counts = {b: v for b, v in counts.items() if b in _mine}
        week_totals = [sum(v[i] for v in counts.values()) for i in range(weeks)]
    cfg = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    spikes = _spikes_from(counts, int(cfg.get("spike_min_attempts", 5)), float(cfg.get("spike_multiplier", 3)), weeks) if cfg.get("spike_alert_enabled", True) else []
    branches = [{"branch": b, "total": sum(v), "weekly": v} for b, v in counts.items()]
    branches.sort(key=lambda x: -x["total"])
    return {"weeks": weeks, "labels": labels, "week_totals": week_totals,
            "branches": branches, "total": sum(week_totals), "spikes": spikes}


@router.get("/screenshot-attempts")
async def list_screenshot_attempts(
    employee_id: str = Query(...),
    limit: int = Query(200),
    q: str = Query(None),
    method: str = Query(None),
    platform: str = Query(None),
    date_from: str = Query(None),
    date_to: str = Query(None),
    branch: str = Query(None),
):
    """Admins + senior/director roles — screenshot attempts for the Security Log,
    with optional filters (search by staff/page, method, platform, date range,
    and store for drill-down). `at` is stored as a UAE wall-clock ISO string so
    the YYYY-MM-DD prefixes sort/compare correctly for the date-range filter."""
    if not await _can_view_security(employee_id):
        raise HTTPException(status_code=403, detail="Only admins and directors can view security events")
    scope = await _scope_ids(employee_id)
    query = {"type": "screenshot_attempt"}
    if scope is not None:
        query["employee_id"] = {"$in": scope}
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"employee_id": rx}, {"name": rx}, {"page": rx}]
    if method:
        query["method"] = method
    if platform:
        query["platform"] = platform
    if branch:
        # Drill-down: events carry no branch, so map the store to its staff ids.
        if branch == "Unassigned":
            query["employee_id"] = {"$in": ["", None]} if scope is None else {"$in": ["__no_match__"]}
        else:
            us = await db["users"].find(
                {"$or": [{"branch_id": branch}, {"branch": branch}, {"store": branch}]},
                {"_id": 0, "employee_id": 1},
            ).to_list(5000)
            _ids = [u["employee_id"] for u in us if u.get("employee_id")]
            if scope is not None:
                _ids = [i for i in _ids if i in set(scope)]
            query["employee_id"] = {"$in": _ids or ["__no_match__"]}
    if date_from or date_to:
        rng = {}
        if date_from:
            rng["$gte"] = f"{date_from}T00:00:00"
        if date_to:
            # 'z' sorts after any same-day '+00:00' offset → inclusive end of day.
            rng["$lte"] = f"{date_to}T23:59:59.999999z"
        query["at"] = rng
    lim = min(int(limit or 200), 1000)
    rows = await db[EVENTS_COL].find(query, {"_id": 0}).sort("at", -1).limit(lim).to_list(lim)
    # unseen count in the last 24h helps the admin badge
    day_ago = (datetime.now(timezone.utc) + timedelta(hours=4) - timedelta(days=1)).isoformat()
    recent = [r for r in rows if (r.get("at") or "") >= day_ago]
    _base = {"type": "screenshot_attempt"} if scope is None else {"type": "screenshot_attempt", "employee_id": {"$in": scope}}
    methods = await db[EVENTS_COL].distinct("method", _base)
    platforms = await db[EVENTS_COL].distinct("platform", _base)
    total_all = await db[EVENTS_COL].count_documents(_base)
    return {"attempts": rows, "total": len(rows), "total_all": total_all, "last_24h": len(recent),
            "scoped": scope is not None,
            "methods": sorted([m for m in methods if m]),
            "platforms": sorted([p for p in platforms if p])}


# ── Blocked impersonation attempts (identity gate 403s) ──────────────────
@router.get("/blocked-attempts")
async def list_blocked_attempts(
    request: Request,
    q: str = Query("", description="name / id / path search"),
    days: int = Query(30, ge=1, le=365),
    limit: int = Query(300, ge=1, le=2000),
):
    """Requests the session gate refused because the caller claimed another
    identity (requested_by / employee_id ≠ signed-in user). Admin + leadership."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not await _can_view_security(actor.get("employee_id", "")):
        raise HTTPException(status_code=403, detail="Not allowed to view the Security Log")
    scope = await _scope_ids(actor.get("employee_id", ""))
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    query: dict = {"type": "identity_mismatch", "at": {"$gte": since}}
    if scope is not None:
        query["employee_id"] = {"$in": scope}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"name": rx}, {"employee_id": rx}, {"path": rx}, {"claimed_value": rx}]
    rows = await db[EVENTS_COL].find(query, {"_id": 0}).sort("at", -1).limit(limit).to_list(limit)
    ids = {r.get("claimed_value") for r in rows if r.get("claimed_value")} | {r.get("employee_id") for r in rows if r.get("employee_id")}
    names = {}
    if ids:
        async for u in db["users"].find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1}):
            names[u["employee_id"]] = u
    for r in rows:
        cu = names.get(r.get("claimed_value") or "")
        r["claimed_name"] = (cu or {}).get("name", "")
        r["claimed_role"] = (cu or {}).get("role", "")
        if not r.get("name"):
            r["name"] = (names.get(r.get("employee_id") or "") or {}).get("name", "")
    offenders: dict = {}
    for r in rows:
        k = r.get("employee_id") or "?"
        o = offenders.setdefault(k, {"employee_id": k, "name": r.get("name") or "", "role": r.get("role") or "", "count": 0, "last_at": r.get("at")})
        o["count"] += 1
    day_ago = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    _base = {"type": "identity_mismatch"} if scope is None else {"type": "identity_mismatch", "employee_id": {"$in": scope}}
    total_all = await db[EVENTS_COL].count_documents(_base)
    last_24h = await db[EVENTS_COL].count_documents({**_base, "at": {"$gte": day_ago}})
    return {
        "attempts": rows, "total": len(rows), "total_all": total_all, "last_24h": last_24h, "days": days,
        "scoped": scope is not None,
        "offenders": sorted(offenders.values(), key=lambda o: -o["count"]),
    }


@router.get("/blocked-attempts/summary")
async def blocked_attempts_summary(request: Request):
    """Tiny payload for the portal menu badge."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not await _can_view_security(actor.get("employee_id", "")):
        raise HTTPException(status_code=403, detail="Not allowed")
    scope = await _scope_ids(actor.get("employee_id", ""))
    _base = {"type": "identity_mismatch"} if scope is None else {"type": "identity_mismatch", "employee_id": {"$in": scope}}
    day_ago = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    return {
        "last_24h": await db[EVENTS_COL].count_documents({**_base, "at": {"$gte": day_ago}}),
        "total_all": await db[EVENTS_COL].count_documents(_base),
    }


@router.get("/view-as")
async def list_view_as(request: Request, days: int = Query(30, ge=1, le=365), q: str = Query("")):
    """pt.617 — View As Staff: who looked at the app / portal as whom, when, from where and for how long."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not await _can_view_security(actor.get("employee_id", "")):
        raise HTTPException(status_code=403, detail="Not allowed to view the Security Log")
    scope = await _scope_ids(actor.get("employee_id", ""))
    now = datetime.now(timezone.utc)
    query: dict = {"type": "view_as", "at": {"$gte": (now - timedelta(days=days)).isoformat()}}
    if scope is not None:
        query["target_id"] = {"$in": scope}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"name": rx}, {"employee_id": rx}, {"target_name": rx}, {"target_id": rx}]
    rows = await db[EVENTS_COL].find(query, {"_id": 0}).sort("at", -1).limit(500).to_list(500)
    for r in rows:
        waiting = bool(r.pop("handoff_hash", None))   # pt.619 — a one-click link that was never opened in the staff app
        end = r.get("ended_at") or (r.get("expires_at") if (r.get("expires_at") or "") <= now.isoformat() else None)
        last = min(end or now.isoformat(), r.get("last_seen_at") or end or now.isoformat()) if end else None
        r["open"] = end is None and not waiting
        r["state"] = "not_opened" if waiting else "open" if end is None else "ended"
        r["until"] = end
        try:
            r["minutes"] = max(1, round((datetime.fromisoformat(last or now.isoformat()) - datetime.fromisoformat(r["at"])).total_seconds() / 60))
        except Exception:  # noqa: BLE001
            r["minutes"] = None
        if waiting:
            r["minutes"] = None
    return {"views": rows, "total": len(rows), "days": days, "scoped": scope is not None}


@router.get("/auto-locks")
async def list_auto_locks(request: Request, days: int = Query(30, ge=1, le=365)):
    """Accounts currently auto-locked (impersonation streak) + recent lock history,
    plus new-device sign-ins for the same window (for the Security Log panel)."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not await _can_view_security(actor.get("employee_id", "")):
        raise HTTPException(status_code=403, detail="Not allowed to view the Security Log")
    scope = await _scope_ids(actor.get("employee_id", ""))
    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).isoformat()
    current = []
    _lock_q = {"locked_until": {"$gt": now}} if scope is None else {"locked_until": {"$gt": now}, "employee_id": {"$in": scope}}
    async for u in db["users"].find(_lock_q, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "locked_until": 1, "locked_at": 1, "lock_attempt_count": 1}):
        for k in ("locked_until", "locked_at"):
            if isinstance(u.get(k), datetime):
                u[k] = (u[k] if u[k].tzinfo else u[k].replace(tzinfo=timezone.utc)).isoformat()
        current.append(u)
    history = _in_scope(await db[EVENTS_COL].find({"type": "auto_lock", "at": {"$gte": since}}, {"_id": 0}).sort("at", -1).to_list(200), scope)
    new_devices = _in_scope(await db[EVENTS_COL].find({"type": "new_device_login", "at": {"$gte": since}}, {"_id": 0}).sort("at", -1).to_list(300), scope)
    geo_flags = _in_scope(await db[EVENTS_COL].find({"type": "geo_login", "at": {"$gte": since}}, {"_id": 0}).sort("at", -1).to_list(300), scope)
    from helpers.security_alerts import impersonation_settings
    return {"current": current, "history": history, "new_devices": new_devices, "geo_flags": geo_flags, "scoped": scope is not None, "settings": await impersonation_settings()}


@router.get("/today")
async def security_today(request: Request):
    """Compact 24h picture for the app dashboard card (admins / leadership):
    blocked impersonation attempts, new-device sign-ins, location flags,
    auto-locks, plus the latest few events for the expandable list."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not can_view_security_today(actor):
        raise HTTPException(status_code=403, detail="Not allowed")
    # pt.400 — Permission Center decides: Security Log module revoked → no card
    from helpers.permissions import verify_permission as _rbac_ok
    if not await _rbac_ok(str(actor.get("employee_id") or ""), "security_log", "view"):
        raise HTTPException(status_code=403, detail="Security Log is not enabled for you (Permission Center)")
    now = datetime.now(timezone.utc)
    day_ago = (now - timedelta(days=1)).isoformat()
    q24 = {"at": {"$gte": day_ago}}
    # pt.263 — the 7 reads run concurrently (one Atlas round-trip instead of seven)
    blocked, new_dev, geo, locks24, locks_now, shots, logins = await asyncio.gather(
        db[EVENTS_COL].find({"type": "identity_mismatch", **q24}, {"_id": 0, "employee_id": 1, "name": 1, "claimed_value": 1, "claimed_name": 1, "path": 1, "at": 1}).sort("at", -1).to_list(2000),
        db[EVENTS_COL].find({"type": "new_device_login", **q24}, {"_id": 0, "employee_id": 1, "name": 1, "device_label": 1, "ip": 1, "geo": 1, "at": 1}).sort("at", -1).to_list(500),
        db[EVENTS_COL].find({"type": "geo_login", **q24}, {"_id": 0, "employee_id": 1, "name": 1, "device_label": 1, "geo": 1, "geo_flags": 1, "at": 1}).sort("at", -1).to_list(500),
        db[EVENTS_COL].find({"type": "auto_lock", **q24}, {"_id": 0, "employee_id": 1, "name": 1, "attempts": 1, "locked_until": 1, "at": 1}).sort("at", -1).to_list(200),
        db["users"].count_documents({"locked_until": {"$gt": now}}),
        db[EVENTS_COL].count_documents({"type": "screenshot_attempt", **q24}),
        db["sessions"].count_documents({"created_at": {"$gte": now - timedelta(days=1)}}),
    )
    people = {b.get("employee_id") for b in blocked}

    def _place(g):
        g = g or {}
        return ", ".join([x for x in (g.get("city"), g.get("country")) if x and x not in ("Unknown", "Local")])

    recent = []
    for b in blocked[:6]:
        recent.append({"kind": "blocked", "at": b["at"], "who": b.get("name") or b.get("employee_id"), "employee_id": b.get("employee_id"),
                       "text": f"tried to act as {b.get('claimed_name') or b.get('claimed_value') or '?'}"})
    for d in new_dev[:6]:
        recent.append({"kind": "device", "at": d["at"], "who": d.get("name") or d.get("employee_id"), "employee_id": d.get("employee_id"),
                       "text": f"new device · {d.get('device_label') or '?'}" + (f" · {_place(d.get('geo'))}" if _place(d.get('geo')) else "")})
    for g in geo[:6]:
        lab = "outside UAE" if "outside_uae" in (g.get("geo_flags") or []) else "new location"
        recent.append({"kind": "geo", "at": g["at"], "who": g.get("name") or g.get("employee_id"), "employee_id": g.get("employee_id"),
                       "text": f"{lab} · {_place(g.get('geo')) or 'unknown place'}"})
    for l in locks24[:6]:
        recent.append({"kind": "lock", "at": l["at"], "who": l.get("name") or l.get("employee_id"), "employee_id": l.get("employee_id"),
                       "text": f"auto-locked after {l.get('attempts')} attempts"})
    recent.sort(key=lambda r: r["at"], reverse=True)
    return {
        "blocked_24h": len(blocked), "blocked_people_24h": len(people), "new_devices_24h": len(new_dev),
        "geo_flags_24h": len(geo), "outside_uae_24h": len([g for g in geo if "outside_uae" in (g.get("geo_flags") or [])]),
        "locks_24h": len(locks24), "locks_now": locks_now, "screenshots_24h": shots, "logins_24h": logins,
        "recent": recent[:10], "generated_at": now.isoformat(),
    }


# ── Travel whitelist — foreign sign-ins during a declared trip don't raise flags ──
TRAVEL_COL = "travel_windows"


def _can_manage_travel(actor: dict) -> bool:
    from helpers.session_auth import actor_rank
    return actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() in ("hr", "coo")


def _valid_date(s: str) -> bool:
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}$", str(s or "")))


@router.get("/travel")
async def list_travel(request: Request, employee_id: str = Query(""), include_past: bool = Query(False)):
    actor = (getattr(request.state, "auth_user", None) or {})
    if not await _can_view_security(actor.get("employee_id", "")):
        raise HTTPException(status_code=403, detail="Not allowed")
    from helpers.security_alerts import RECENT_TRAVEL_DAYS
    q: dict = {"active": True}
    if employee_id.strip():
        q["employee_id"] = employee_id.strip()
    today = _uae_today()
    if not include_past:  # keep windows that ended in the last few days visible ("ended" → one-tap Extend)
        q["to_date"] = {"$gte": (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=RECENT_TRAVEL_DAYS)).strftime("%Y-%m-%d")}
    rows = await db[TRAVEL_COL].find(q, {"_id": 0}).sort("from_date", 1).to_list(500)
    for r in rows:
        if r["to_date"] == today:
            r["status"] = "ending"
        elif r["from_date"] <= today <= r["to_date"]:
            r["status"] = "active"
        elif r["from_date"] > today:
            r["status"] = "upcoming"
        else:
            r["status"] = "ended" if r["to_date"] >= (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=RECENT_TRAVEL_DAYS)).strftime("%Y-%m-%d") else "past"
        r["ends_today"] = r["to_date"] == today
    return {"travel": rows, "today": today, "can_manage": _can_manage_travel(actor),
            "ending_today": len([r for r in rows if r["ends_today"]])}


@router.post("/travel")
async def add_travel(request: Request, body: dict = Body(...)):
    actor = (getattr(request.state, "auth_user", None) or {})
    if not _can_manage_travel(actor):
        raise HTTPException(status_code=403, detail="Only HR / admins can mark someone as travelling")
    eid = str(body.get("employee_id") or "").strip()
    frm, to = str(body.get("from_date") or "").strip(), str(body.get("to_date") or "").strip()
    if not eid or not _valid_date(frm) or not _valid_date(to):
        raise HTTPException(status_code=400, detail="employee_id, from_date and to_date (YYYY-MM-DD) are required")
    if to < frm:
        raise HTTPException(status_code=400, detail="to_date must be on or after from_date")
    if (datetime.strptime(to, "%Y-%m-%d") - datetime.strptime(frm, "%Y-%m-%d")).days > 120:
        raise HTTPException(status_code=400, detail="A travel window can cover at most 120 days")
    user = await db["users"].find_one({"employee_id": eid}, {"_id": 0, "name": 1})
    if not user:
        raise HTTPException(status_code=404, detail="Employee not found")
    doc = {
        "id": uuid.uuid4().hex, "employee_id": eid, "name": user.get("name", ""),
        "from_date": frm, "to_date": to, "country": str(body.get("country") or "").strip()[:60],
        "note": str(body.get("note") or "").strip()[:200], "active": True,
        "created_by": actor.get("employee_id"), "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[TRAVEL_COL].insert_one(dict(doc))
    from helpers.audit import log_audit
    await log_audit(employee_id=actor.get("employee_id", ""), action="travel_window_added",
                    details=f"{eid} ({user.get('name','')}) travelling {frm} → {to}" + (f" · {doc['country']}" if doc["country"] else ""))
    return {"success": True, "travel": doc}


@router.post("/travel/{travel_id}/cancel")
async def cancel_travel(travel_id: str, request: Request):
    actor = (getattr(request.state, "auth_user", None) or {})
    if not _can_manage_travel(actor):
        raise HTTPException(status_code=403, detail="Only HR / admins can change travel windows")
    r = await db[TRAVEL_COL].update_one({"id": travel_id, "active": True}, {"$set": {"active": False, "cancelled_by": actor.get("employee_id"), "cancelled_at": datetime.now(timezone.utc).isoformat()}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Travel window not found")
    return {"success": True}


@router.post("/travel/{travel_id}/extend")
async def extend_travel(travel_id: str, request: Request, body: dict = Body(default={})):
    """One-tap extend: new to_date = max(to_date, today) + days (default 7, window capped at 120 days)."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not _can_manage_travel(actor):
        raise HTTPException(status_code=403, detail="Only HR / admins can change travel windows")
    try:
        days = int(body.get("days") or 7)
    except (TypeError, ValueError):
        days = 7
    if not 1 <= days <= 60:
        raise HTTPException(status_code=400, detail="days must be between 1 and 60")
    w = await db[TRAVEL_COL].find_one({"id": travel_id, "active": True}, {"_id": 0})
    if not w:
        raise HTTPException(status_code=404, detail="Travel window not found")
    base = max(datetime.strptime(w["to_date"], "%Y-%m-%d"), datetime.strptime(_uae_today(), "%Y-%m-%d"))
    new_to = (base + timedelta(days=days)).strftime("%Y-%m-%d")
    if (datetime.strptime(new_to, "%Y-%m-%d") - datetime.strptime(w["from_date"], "%Y-%m-%d")).days > 120:
        raise HTTPException(status_code=400, detail="A travel window can cover at most 120 days — add a new window instead")
    await db[TRAVEL_COL].update_one({"id": travel_id}, {"$set": {"to_date": new_to, "extended_by": actor.get("employee_id"), "extended_at": datetime.now(timezone.utc).isoformat()},
                                                        "$inc": {"extensions": 1}})
    from helpers.audit import log_audit
    await log_audit(employee_id=actor.get("employee_id", ""), action="travel_window_extended",
                    details=f"{w['employee_id']} ({w.get('name','')}) travel extended {w['to_date']} → {new_to} (+{days}d)")
    return {"success": True, "id": travel_id, "from_date": w["from_date"], "to_date": new_to, "previous_to_date": w["to_date"]}


@router.get("/travel/nudge/preview")
async def travel_nudge_preview(request: Request):
    actor = (getattr(request.state, "auth_user", None) or {})
    if not await _can_view_security(actor.get("employee_id", "")):
        raise HTTPException(status_code=403, detail="Not allowed")
    from helpers.security_alerts import fire_travel_ending_nudges
    return await fire_travel_ending_nudges(dry_run=True)


@router.post("/travel/nudge/run-now")
async def travel_nudge_run_now(request: Request, force: bool = Query(True)):
    actor = (getattr(request.state, "auth_user", None) or {})
    if not _can_manage_travel(actor):
        raise HTTPException(status_code=403, detail="Only HR / admins can send the travel nudge")
    from helpers.security_alerts import fire_travel_ending_nudges
    return await fire_travel_ending_nudges(force=force)


def _uae_today() -> str:
    return datetime.now(timezone(timedelta(hours=4))).strftime("%Y-%m-%d")


# ── Event lists for the app's Security Today tap-through ──────────────────
def _notify_meta(r: dict) -> str:
    """pt.253 — owner is told by e-mail now; older rows carry the WhatsApp status."""
    em = r.get("email")
    if em and em != "—":
        return f"Email {em}" + (f" ({r.get('email_kind')})" if r.get("email_kind") else "")
    return f"WhatsApp {r.get('whatsapp') or ''}"


@router.get("/events")
async def security_events(request: Request, kind: str = Query("blocked"), days: int = Query(1, ge=1, le=90), limit: int = Query(200, ge=1, le=1000)):
    actor = (getattr(request.state, "auth_user", None) or {})
    if not can_view_security_today(actor):
        raise HTTPException(status_code=403, detail="Not allowed")
    from helpers.session_auth import actor_rank
    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).isoformat()
    type_map = {"blocked": "identity_mismatch", "device": "new_device_login", "geo": "geo_login", "lock": "auto_lock"}
    if kind not in type_map:
        raise HTTPException(status_code=400, detail="kind must be blocked|device|geo|lock")
    rows = await db[EVENTS_COL].find({"type": type_map[kind], "at": {"$gte": since}}, {"_id": 0}).sort("at", -1).limit(limit).to_list(limit)

    def _place(g):
        g = g or {}
        return ", ".join([x for x in (g.get("city"), g.get("country")) if x and x not in ("Unknown", "Local")])

    items = []
    for r in rows:
        base = {"at": r.get("at"), "employee_id": r.get("employee_id"), "who": r.get("name") or r.get("employee_id") or "?", "role": r.get("role") or ""}
        if kind == "blocked":
            items.append({**base, "text": f"tried to act as {r.get('claimed_name') or r.get('claimed_value') or '?'}", "sub": f"{r.get('method','')} {r.get('path','')}", "meta": f"{r.get('device_label') or ''} · {r.get('ip') or ''}".strip(" ·"), "claimed": r.get("claimed_value")})
        elif kind == "device":
            items.append({**base, "text": r.get("device_label") or "Unknown device", "sub": _place(r.get("geo")) or (r.get("ip") or ""), "meta": f"{r.get('via') or ''} · {_notify_meta(r)}".strip(" ·")})
        elif kind == "geo":
            out = "outside_uae" in (r.get("geo_flags") or [])
            rt = r.get("recent_travel") or {}
            items.append({**base, "text": ("Outside UAE" if out else "New city") + " · " + (_place(r.get("geo")) or "unknown place"),
                          "sub": (r.get("device_label") or "") + (f" · recently travelling (until {rt.get('to_date','')[8:10]}/{rt.get('to_date','')[5:7]}{' · ' + rt['country'] if rt.get('country') else ''})" if rt else ""),
                          "meta": f"{r.get('ip') or ''} · {_notify_meta(r)}".strip(" ·"), "flag": "outside_uae" if out else "new_city", "recent_travel": rt or None})
        else:
            items.append({**base, "text": f"Auto-locked after {r.get('attempts')} blocked attempts", "sub": f"until {r.get('locked_until', '')[:16].replace('T', ' ')} UTC", "meta": f"HR notified: {len(r.get('notified_hr') or [])}"})
    out: dict = {"kind": kind, "days": days, "items": items, "total": len(items)}
    if kind == "lock":
        cur = []
        async for u in db["users"].find({"locked_until": {"$gt": now}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "locked_until": 1, "lock_attempt_count": 1}):
            lu = u["locked_until"] if u["locked_until"].tzinfo else u["locked_until"].replace(tzinfo=timezone.utc)
            u["locked_until"] = lu.isoformat()
            cur.append(u)
        out["current_locks"] = cur
        out["can_unlock"] = actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() == "hr"
    if kind == "geo":
        out["travel_active"] = await db[TRAVEL_COL].count_documents({"active": True, "from_date": {"$lte": _uae_today()}, "to_date": {"$gte": _uae_today()}})
    return out


# ── pt.256 — Tap-to-lock: manual account lock from the digest / Security Log ──
LOCK_PRESETS = {30: "30 minutes", 120: "2 hours", 1440: "24 hours", 0: "until HR unlocks"}


def _can_lock(actor: dict) -> bool:
    from helpers.session_auth import actor_rank
    return actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() == "hr"


@router.get("/lock-account/{employee_id}")
async def lock_account_preview(employee_id: str, request: Request):
    """Everything the confirm dialog needs: who, current lock, live sessions, last sign-in, today's flags."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not await _can_view_security(actor.get("employee_id", "")):
        raise HTTPException(status_code=403, detail="Not allowed")
    from helpers.security_alerts import lock_remaining, _place, UAE
    from helpers.session_auth import actor_rank
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "branch": 1,
                                                                 "is_active": 1, "locked_until": 1, "lock_reason": 1, "locked_by": 1, "is_admin": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    until = lock_remaining(u)
    since = datetime.now(timezone.utc) - timedelta(days=1)
    sessions = await db.sessions.find({"employee_id": employee_id, "active": True}, {"_id": 0, "device_label": 1, "geo": 1, "created_at": 1, "ip": 1}).sort("created_at", -1).to_list(50)
    last = await db.sessions.find_one({"employee_id": employee_id}, {"_id": 0, "device_label": 1, "geo": 1, "created_at": 1, "ip": 1, "flags": 1}, sort=[("created_at", -1)])
    day_sessions = await db.sessions.find({"employee_id": employee_id, "created_at": {"$gte": since.replace(tzinfo=None)}}, {"_id": 0, "geo": 1, "flags": 1}).to_list(500)
    countries = sorted({(s.get("geo") or {}).get("country") for s in day_sessions if (s.get("geo") or {}).get("country") not in (None, "", "Unknown", "Local")})
    new_devs = sum(1 for s in day_sessions if "new_device" in (s.get("flags") or []))
    return {"employee_id": employee_id, "name": u.get("name"), "role": u.get("role"), "branch": u.get("branch_id") or u.get("branch") or "",
            "is_active": u.get("is_active", True), "can_lock": _can_lock(actor) and actor_rank(u) < 1000 and employee_id != actor.get("employee_id"),
            "protected": actor_rank(u) >= 1000, "currently_locked": bool(until), "locked_until": until.isoformat() if until else None,
            "lock_reason": u.get("lock_reason"), "locked_by": u.get("locked_by"),
            "active_sessions": len(sessions), "last_login": ({"device": last.get("device_label"), "place": _place(last), "ip": last.get("ip"),
                                                             "at": (last["created_at"].replace(tzinfo=timezone.utc) if last["created_at"].tzinfo is None else last["created_at"]).astimezone(UAE).strftime("%d/%m/%Y %H:%M") if isinstance(last.get("created_at"), datetime) else None,  # date-fmt-ok
                                                             "flags": last.get("flags") or []} if last else None),
            "last_24h": {"logins": len(day_sessions), "countries": countries, "new_devices": new_devs}, "presets": LOCK_PRESETS}


@router.post("/lock-account/{employee_id}")
async def lock_account(employee_id: str, request: Request, body: dict = Body(default={})):
    """Lock now: blocks sign-in, signs the person out on every device, tells HR."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not _can_lock(actor):
        raise HTTPException(status_code=403, detail="Only HR / SuperAdmin can lock accounts")
    if employee_id == actor.get("employee_id"):
        raise HTTPException(status_code=400, detail="You cannot lock your own account")
    from helpers.session_auth import actor_rank, bump_session_epoch, invalidate_user_cache
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    if actor_rank(u) >= 1000:
        raise HTTPException(status_code=400, detail="SuperAdmin-equivalent accounts cannot be locked here")
    try:
        minutes = int(body.get("minutes") if body.get("minutes") is not None else 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="minutes must be a number")
    if minutes < 0 or minutes > 43200:
        raise HTTPException(status_code=400, detail="minutes must be between 0 (until unlocked) and 43200")
    note = str(body.get("reason") or "").strip()[:300]
    now = datetime.now(timezone.utc)
    until = now + (timedelta(minutes=minutes) if minutes else timedelta(days=3650))
    await db.users.update_one({"employee_id": employee_id}, {"$set": {"locked_until": until, "lock_reason": "manual", "locked_at": now,
                                                                    "locked_by": actor.get("employee_id"), "lock_note": note, "lock_reminded_at": None}})
    invalidate_user_cache(employee_id)
    await bump_session_epoch(employee_id)  # signs out every device
    label = LOCK_PRESETS.get(minutes, f"{minutes} min")
    from helpers.audit import log_audit
    await log_audit(employee_id=employee_id, action="account_locked",
                    details=f"Locked by {actor.get('name') or actor.get('employee_id')} ({actor.get('employee_id')}) for {label}" + (f" — {note}" if note else "") + " · signed out everywhere")
    from helpers.security_alerts import _hr_targets, _fmt_uae
    ids, _phones, emails = await _hr_targets()
    who = f"{u.get('name') or employee_id} ({employee_id}{', ' + u['role'] if u.get('role') else ''})"
    title = "Account locked by " + (actor.get("name") or actor.get("employee_id") or "admin")
    msg = f"{who} was locked for {label}" + (f" — {note}" if note else "") + f". Signed out on every device. Unlock: Security Log → Auto-locked accounts, or Password Management."
    for hid in set(ids) - {actor.get("employee_id")}:
        await create_notification(title=title, message=msg, notification_type="security_manual_lock", recipient_employee_id=hid,
                                  reference_type="user", reference_id=employee_id)
    email_status = "no recipients"
    if emails:
        try:
            from routes.email_service import send_email
            html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937'><h2 style='color:#B91C1C;margin:0 0 8px'>🔒 {title}</h2><p>{msg}</p>"
                    f"<p style='color:#6B7280;font-size:12px'>{_fmt_uae(now)} GST · Nishka One session security.</p></div>")
            res = await send_email(emails, f"[Nishka One Security] Locked: {who}", html)
            email_status = "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])
        except Exception as e:
            email_status = f"failed: {e}"[:80]
    # pt.257 — tell the locked person (what happened, until when, whom to contact)
    from helpers.security_alerts import notify_locked_person
    person_mail = await notify_locked_person(employee_id, until, "manual", by_name=actor.get("name") or "", note=note, minutes=minutes)
    await db[EVENTS_COL].insert_one({"type": "manual_lock", "employee_id": employee_id, "name": u.get("name"), "role": u.get("role"), "minutes": minutes,
                                     "locked_until": until.isoformat(), "by": actor.get("employee_id"), "by_name": actor.get("name"), "note": note,
                                     "notified_hr": ids, "email": email_status, "person_email": person_mail, "at": now.isoformat()})
    return {"success": True, "employee_id": employee_id, "name": u.get("name"), "locked_until": until.isoformat(), "label": label,
            "signed_out_everywhere": True, "hr_notified": sorted(set(ids) - {actor.get("employee_id")}), "email": email_status, "person_email": person_mail}


@router.post("/lock-reminders/run-now")
async def lock_reminders_run_now(request: Request, min_hours: int = Query(24, ge=0, le=720)):
    """Manual trigger of the 'lock still open after 24h' HR reminder (HR / SuperAdmin)."""
    actor = (getattr(request.state, "auth_user", None) or {})
    if not _can_lock(actor):
        raise HTTPException(status_code=403, detail="Only HR / SuperAdmin")
    from helpers.security_alerts import remind_open_locks
    return await remind_open_locks(min_hours=min_hours)
