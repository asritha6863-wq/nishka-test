"""pt.488 — Staff GP targets: WhatsApp the Store Directors on the 3rd when targets are still empty · Opening pack
(a store's Target-sheet GP shared across its sales staff by role, pre-filled for the director to adjust)."""
import asyncio
import calendar
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from database import db
from helpers.branch_scope import get_user_allowed_branches, normalize_branch

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sales-dashboard/targets", tags=["targets-ops"])

SETTINGS = "missing_target_alert_settings"
LOG = "missing_target_alert_log"
ADMIN_ROLES = {"hr", "superadmin"}
ADMIN_IDS = {"007"}
_USER_FIELDS = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "is_active": 1, "is_test_account": 1,
                "mobile": 1, "phone": 1, "whatsapp": 1, "mobile_number": 1, "whatsapp_number": 1, "official_mobile": 1, "personal_mobile": 1}


def _uae_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=4)


def _label(y: int, m: int) -> str:
    return f"{calendar.month_name[m]} {y}"


async def _user(eid: str) -> Optional[dict]:
    return await db.users.find_one({"employee_id": str(eid)}, _USER_FIELDS)


async def _admin(employee_id: str) -> dict:
    u = await _user(employee_id) or {}
    if not ((u.get("role") or "").lower() in ADMIN_ROLES or str(employee_id) in ADMIN_IDS):
        raise HTTPException(status_code=403, detail="HR / owner only")
    return u


async def get_alert_settings() -> dict:
    d = await db[SETTINGS].find_one({"_id": "settings"}) or {}
    return {"enabled": d.get("enabled", True), "day": int(d.get("day") or 3),
            "hour_uae": int(d["hour_uae"]) if d.get("hour_uae") is not None else 10, "last_sent": d.get("last_sent")}


async def _roster(year: int, month: int, branch: Optional[str] = None):
    """(sp_map, gp targets, best target docs, active users by UPPER name) — the Set-Targets roster for the month."""
    from routes.sales_dashboard.core import EMP_TARGETS_COL, aggregate_salespeople_performance
    from helpers.salesperson_match import build_target_maps
    sp_map, _blocked = await aggregate_salespeople_performance(year, month, branch=branch)
    rows = await db[EMP_TARGETS_COL].find({"year": year, "month": month}, {"_id": 0}).to_list(None)
    _sales_t, gp_t, best = await build_target_maps(db, rows)
    users: Dict[str, dict] = {}
    async for u in db.users.find({"is_active": {"$ne": False}}, _USER_FIELDS):
        nm = " ".join((u.get("name") or "").upper().split())
        if nm:
            users[nm] = u
    return sp_map, gp_t, best, users


async def missing_targets(year: int, month: int) -> Dict[str, List[dict]]:
    """{STORE: [staff with NO GP target]} — real, active staff on the roster; people tagged on leave / new joiner /
    resigned / other in Target Reminder are left out (they are not 'missing')."""
    sp_map, gp_t, _best, users = await _roster(year, month)
    tagged_ids, tagged_names = set(), set()
    async for r in db.staff_target_reasons.find({"year": year, "month": month}, {"_id": 0}):
        if (r.get("reason") or "needs_target") == "needs_target":
            continue
        if r.get("employee_id"):
            tagged_ids.add(str(r["employee_id"]))
        if r.get("sales_person_name"):
            tagged_names.add(" ".join(r["sales_person_name"].upper().split()))
    out: Dict[str, List[dict]] = {}
    for key, s in sp_map.items():
        u = users.get(" ".join(key.split()))
        if not u or u.get("is_test_account") or float(gp_t.get(key, 0) or 0) > 0:
            continue
        if str(u.get("employee_id")) in tagged_ids or " ".join(key.split()) in tagged_names:
            continue
        br = normalize_branch(s.get("branch") or "")
        if not br or br == "HO":
            continue
        out.setdefault(br, []).append({"employee_id": u.get("employee_id"), "name": u.get("name"), "designation": u.get("designation") or ""})
    for v in out.values():
        v.sort(key=lambda x: x["name"] or "")
    return dict(sorted(out.items()))


def _store_line(branch: str, people: List[dict], cap: int = 8) -> str:
    names = [(p["name"] or "").strip(" .").title() for p in people]
    more = f" +{len(names) - cap} more" if len(names) > cap else ""
    return f"{branch} {len(names)} ({', '.join(names[:cap])}{more})"


def alert_text(first: str, year: int, month: int, stores: Dict[str, List[dict]]) -> tuple:
    n = sum(len(v) for v in stores.values())
    title = f"{_label(year, month)} staff GP targets missing"
    body = (f"Hi {first}. {_label(year, month)} staff GP targets are still empty for {n} staff: "
            + " · ".join(_store_line(b, p) for b, p in stores.items())
            + ". Please set them today in Nishka One → Set Targets. Tag anyone on leave or newly joined in Target Reminder so they drop off this list.")
    return title, body


async def _director_stores(missing: Dict[str, List[dict]], actor_is_test: bool) -> Dict[str, Dict[str, List[dict]]]:
    from routes.sales_dashboard.targets import branch_directors
    per: Dict[str, Dict[str, List[dict]]] = {}
    for branch, people in missing.items():
        for d in await branch_directors(branch):
            if actor_is_test and not ((await _user(d)) or {}).get("is_test_account"):
                continue   # QA actors only ever reach QA directors
            per.setdefault(d, {})[branch] = people
    return per


async def run_missing_target_alert(force: bool = False, dry_run: bool = False, requested_by: str = "", only_me: bool = False,
                                   year: Optional[int] = None, month: Optional[int] = None) -> dict:
    from helpers.notifications import create_notification
    from routes.otp_auth import _choose_otp_mobile
    from routes.whatsapp_service import send_whatsapp_text
    cfg = await get_alert_settings()
    now = _uae_now()
    y, m = year or now.year, month or now.month
    key = f"{y}-{m:02d}"
    if not force:
        if not cfg["enabled"]:
            return {"skipped": True, "reason": "disabled"}
        if now.day != cfg["day"] or now.hour < cfg["hour_uae"]:
            return {"skipped": True, "reason": "not alert time"}
        if (cfg.get("last_sent") or {}).get("month") == key:
            return {"skipped": True, "reason": "already sent this month"}
    actor = (await _user(requested_by)) if requested_by else {}
    missing = await missing_targets(y, m)
    per = await _director_stores(missing, bool((actor or {}).get("is_test_account")) and not dry_run)
    if only_me:
        per = {str(requested_by): missing} if missing else {}
    msgs = []
    for d, stores in per.items():
        u = await _user(d)
        if not u or u.get("is_active") is False:
            continue
        first = (u.get("name") or "").split()[0].title() if u.get("name") else "there"
        title, body = alert_text(first, y, m, stores)
        msgs.append({"employee_id": d, "name": u.get("name"), "stores": {b: len(p) for b, p in stores.items()}, "title": title, "text": body,
                     "has_mobile": bool(_choose_otp_mobile(u)[0]) and not u.get("is_test_account"), "_u": u})
    summary = {"month": key, "label": _label(y, m), "stores": {b: len(p) for b, p in missing.items()},
               "staff_missing": sum(len(p) for p in missing.values()),
               "no_director": [b for b in missing if not any(b in mm["stores"] for mm in msgs)] if not only_me else []}
    if dry_run:
        return {"dry_run": True, **summary, "missing": missing, "messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in msgs]}
    sent, belled = [], []
    for mm in msgs:
        u = mm.pop("_u")
        try:
            await create_notification(mm["title"], mm["text"].split(". ", 1)[1] if ". " in mm["text"] else mm["text"], "targets_missing",
                                      recipient_employee_id=mm["employee_id"], reference_type="targets", reference_id=key)
            belled.append(mm["employee_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[missing-targets] bell to %s failed: %s", mm["employee_id"], e)
        mob, _ch = _choose_otp_mobile(u)
        if mob and not u.get("is_test_account"):
            try:
                await send_whatsapp_text(mob, mm["text"], context={"module": "targets", "kind": "missing_gp_targets", "employee_id": mm["employee_id"]})
                sent.append(mm["employee_id"])
            except Exception as e:  # noqa: BLE001
                logger.warning("[missing-targets] WhatsApp to %s failed: %s", mm["employee_id"], e)
    at = datetime.now(timezone.utc).isoformat()
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "at": at, "by": requested_by or "scheduler", "forced": force, "only_me": only_me, **summary,
                              "messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in msgs], "whatsapp_sent": sent, "belled": belled})
    if not only_me and not (actor or {}).get("is_test_account"):
        await db[SETTINGS].update_one({"_id": "settings"}, {"$set": {"last_sent": {"month": key, "at": at, "by": requested_by or "scheduler",
                                                                                   "directors": len(msgs), "whatsapp": len(sent)}}}, upsert=True)
    return {**summary, "directors": len(msgs), "whatsapp_sent": sent, "belled": belled,
            "messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in msgs]}


_task = None


async def _loop():
    logger.info("[missing-targets] 3rd-of-month WhatsApp scheduler started")
    await asyncio.sleep(240)
    while True:
        try:
            res = await run_missing_target_alert()
            if not res.get("skipped"):
                logger.info("[missing-targets] sent: %s directors, %s WhatsApp", res.get("directors"), len(res.get("whatsapp_sent") or []))
        except Exception as e:  # noqa: BLE001
            logger.error("[missing-targets] loop error: %s", e)
        await asyncio.sleep(600)


def start_missing_target_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())


class AlertSettingsBody(BaseModel):
    enabled: Optional[bool] = None
    day: Optional[int] = None
    hour_uae: Optional[int] = None


@router.get("/missing-alert/status")
async def missing_alert_status(employee_id: str = Query(...), year: Optional[int] = Query(None), month: Optional[int] = Query(None)):
    await _admin(employee_id)
    now = _uae_now()
    y, m = year or now.year, month or now.month
    missing = await missing_targets(y, m)
    last = await db[LOG].find_one({"only_me": {"$ne": True}}, {"_id": 0, "messages": 0}, sort=[("at", -1)])
    return {"config": await get_alert_settings(), "month": f"{y}-{m:02d}", "label": _label(y, m),
            "stores": {b: len(p) for b, p in missing.items()}, "staff_missing": sum(len(p) for p in missing.values()), "last_log": last}


@router.post("/missing-alert/run")
async def missing_alert_run(employee_id: str = Query(...), dry_run: bool = Query(True), only_me: bool = Query(False),
                            year: Optional[int] = Query(None), month: Optional[int] = Query(None)):
    """dry_run → every director's message without sending · only_me → the company-wide message to the caller now (test)."""
    await _admin(employee_id)
    return await run_missing_target_alert(force=True, dry_run=dry_run, requested_by=employee_id, only_me=only_me, year=year, month=month)


@router.put("/missing-alert/settings")
async def missing_alert_settings(body: AlertSettingsBody, employee_id: str = Query(...)):
    await _admin(employee_id)
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "day" in upd and not 1 <= upd["day"] <= 28:
        raise HTTPException(status_code=400, detail="day must be 1–28")
    if "hour_uae" in upd and not 0 <= upd["hour_uae"] <= 23:
        raise HTTPException(status_code=400, detail="hour_uae must be 0–23")
    if upd:
        upd["updated_by"] = employee_id
        upd["updated_at"] = datetime.now(timezone.utc).isoformat()
        await db[SETTINGS].update_one({"_id": "settings"}, {"$set": upd}, upsert=True)
    return await get_alert_settings()


# ───────────────────────── Opening pack ─────────────────────────
ROLE_TIERS = [("Senior / Manager", 1.5), ("Executive", 1.25), ("Junior Executive", 1.1), ("Trainee / other", 1.0)]


def role_tier(designation: str, role: str) -> tuple:
    d = (designation or "").upper()
    if (role or "").lower() == "manager" or "MANAGER" in d or "SENIOR" in d:
        return ROLE_TIERS[0]
    if "JUNIOR" in d:
        return ROLE_TIERS[2]
    if "EXECUTIVE" in d:
        return ROLE_TIERS[1]
    return ROLE_TIERS[3]


def split_by_weight(total: float, weights: List[float], step: int = 100) -> List[int]:
    """Shares rounded to `step` (largest-remainder), so equal weights get equal shares wherever possible and they add up to the total."""
    if not weights or total <= 0:
        return [0] * len(weights)
    wsum = sum(weights)
    units = int(round(total / step))
    raw = [units * w / wsum for w in weights]
    vals = [int(r) for r in raw]
    order = sorted(range(len(weights)), key=lambda i: (-(raw[i] - vals[i]), -weights[i], i))
    for i in order[:units - sum(vals)]:
        vals[i] += 1
    return [v * step for v in vals]


async def store_sheet_gp(year: int, month: int) -> Dict[str, float]:
    out: Dict[str, float] = {}
    async for t in db.branch_monthly_targets.find({"year": year, "month": month, "metric": "gp", "category": {"$ne": "__rollup__"}},
                                                  {"_id": 0, "branch": 1, "amount": 1}):
        k = normalize_branch(t.get("branch") or "")
        out[k] = out.get(k, 0.0) + float(t.get("amount") or 0)
    return out


@router.get("/opening-pack")
async def opening_pack(employee_id: str = Query(...), year: int = Query(...), month: int = Query(..., ge=1, le=12), branch: Optional[str] = Query(None)):
    """Stores in the caller's scope whose staff have NO GP target yet but whose Target sheet has a GP figure → that GP shared
    by role (Senior / Manager 1.5 · Executive 1.25 · Junior Executive 1.1 · Trainee 1.0). Nothing is saved here — the
    Set-Targets screen pre-fills the figures and the director adjusts them, adds scheme targets and presses Save."""
    allowed = await get_user_allowed_branches(db, employee_id)
    scope = None if allowed is None else {normalize_branch(b) for b in allowed}
    sheet = await store_sheet_gp(year, month)
    want = normalize_branch(branch) if branch else None
    sp_map, gp_t, best, users = await _roster(year, month)
    by_store: Dict[str, list] = {}
    for key, s in sp_map.items():
        br = normalize_branch(s.get("branch") or "")
        u = users.get(" ".join(key.split()))
        if not br or not u or (scope is not None and br not in scope) or (want and br != want):
            continue
        by_store.setdefault(br, []).append((key, s, u))
    packs = []
    for br, people in sorted(by_store.items()):
        store_gp = round(sheet.get(br, 0.0), 2)
        current_total = sum(float(gp_t.get(k, 0) or 0) for k, _s, _u in people)
        if not want and (store_gp <= 0 or current_total > 0):
            continue
        people.sort(key=lambda p: (-role_tier(p[2].get("designation"), p[2].get("role"))[1], p[2].get("name") or ""))
        tiers = [role_tier(u.get("designation"), u.get("role")) for _k, _s, u in people]
        shares = split_by_weight(store_gp, [t[1] for t in tiers])
        staff = [{"sales_person": s.get("sales_person") or k, "employee_id": u.get("employee_id"), "name": u.get("name"),
                  "designation": u.get("designation") or "", "tier": t[0], "weight": t[1], "proposed_gp": sh,
                  "current_gp": round(float(gp_t.get(k, 0) or 0), 2), "current_scheme": round(float((best.get(k) or {}).get("scheme_target_amount") or 0), 2)}
                 for (k, s, u), t, sh in zip(people, tiers, shares)]
        packs.append({"branch": br, "year": year, "month": month, "label": _label(year, month), "store_gp": store_gp,
                      "store_gp_source": "Target sheet", "staff_gp_total": round(current_total, 2), "staff": staff,
                      "ready": store_gp > 0 and current_total <= 0})
    return {"packs": packs, "tiers": [{"tier": t, "weight": w} for t, w in ROLE_TIERS]}
