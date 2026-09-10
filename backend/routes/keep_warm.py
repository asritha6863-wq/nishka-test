"""pt.251 — Keep-warm: self-ping the public URL so Render never spins the
instance down, then pre-warm the Sales Dashboard cache for leadership who
signed in recently (custom = UAE today, and the current month), so their
first dashboard open is served from cache."""
import asyncio
import logging
import os
import time
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, HTTPException, Request

from database import db

router = APIRouter(prefix="/api/keep-warm", tags=["Keep Warm"])
logger = logging.getLogger(__name__)
UAE = timezone(timedelta(hours=4))
INTERVAL_SEC = int(os.environ.get("KEEP_WARM_INTERVAL_SEC") or 600)
LEADERSHIP_ROLES = ("superadmin", "coo", "chairman", "md")
ACTIVE_DAYS = 7

_state: dict = {"runs": 0, "url": None, "last_run_at": None, "last_ping": None, "last_warm": [], "last_warm_ms": None, "next_run_at": None}


def _self_url() -> str:
    return (os.environ.get("KEEP_WARM_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")


async def self_ping() -> dict:
    url = _self_url()
    _state["url"] = url or None
    if not url:
        return {"ok": False, "skipped": "KEEP_WARM_URL / RENDER_EXTERNAL_URL not set"}
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=25) as c:
            r = await c.get(f"{url}/api/health/ping")
        return {"ok": r.status_code == 200, "status": r.status_code, "ms": int((time.monotonic() - t0) * 1000)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200], "ms": int((time.monotonic() - t0) * 1000)}


async def warm_targets() -> list:
    """Leadership accounts that actually signed in during the last ACTIVE_DAYS."""
    since = datetime.now(timezone.utc) - timedelta(days=ACTIVE_DAYS)
    ids = await db.sessions.distinct("employee_id", {"created_at": {"$gte": since}})
    if not ids:
        return []
    cur = db.users.find({"employee_id": {"$in": ids}, "role": {"$in": list(LEADERSHIP_ROLES)}, "is_active": {"$ne": False}},
                        {"_id": 0, "employee_id": 1, "name": 1, "role": 1})
    return [u async for u in cur]


def _combos(now_uae: datetime) -> list:
    ts = now_uae.strftime("%Y-%m-%d")
    return [
        {"period": "custom", "year": now_uae.year, "month": None, "from_date": ts, "to_date": ts},
        {"period": "month", "year": now_uae.year, "month": now_uae.month, "from_date": None, "to_date": None},
    ]


async def prewarm_dashboard() -> list:
    from routes.sales_dashboard import dashboard as dash
    out = []
    now_uae = datetime.now(UAE)
    for u in await warm_targets():
        eid = u["employee_id"]
        for c in _combos(now_uae):
            key = dash.v2_cache_key(eid, c["period"], c["year"], c["month"], c["from_date"], c["to_date"])
            t0 = time.monotonic()
            row = {"employee_id": eid, "name": u.get("name"), "period": c["period"]}
            try:
                dash._V2_CACHE.pop(key, None)  # recompute so the warm entry is current
                await dash.get_dashboard_v2(employee_id=eid, period=c["period"], year=c["year"], month=c["month"],
                                            from_date=c["from_date"], to_date=c["to_date"], branch=None, article_type=None, purity=None)
                dash._V2_WARM_KEYS.add(key)
                row.update(ok=True, ms=int((time.monotonic() - t0) * 1000))
            except Exception as e:
                row.update(ok=False, error=str(e)[:200], ms=int((time.monotonic() - t0) * 1000))
            out.append(row)
            await asyncio.sleep(0.3)
    return out


async def run_keep_warm() -> dict:
    t0 = time.monotonic()
    ping = await self_ping()
    warm = await prewarm_dashboard()
    _state.update(runs=_state["runs"] + 1, last_run_at=datetime.now(timezone.utc).isoformat(), last_ping=ping,
                  last_warm=warm, last_warm_ms=int((time.monotonic() - t0) * 1000))
    logger.info(f"[keep-warm] ping={ping.get('ok')} warmed={len(warm)} in {_state['last_warm_ms']}ms")
    return {"ping": ping, "warmed": warm, "total_ms": _state["last_warm_ms"]}


async def _loop():
    logger.info(f"[keep-warm] loop started (every {INTERVAL_SEC}s, url={_self_url() or 'unset'})")
    await asyncio.sleep(20)  # let startup settle
    while True:
        try:
            await run_keep_warm()
        except Exception as e:
            logger.error(f"[keep-warm] run failed: {e}")
        _state["next_run_at"] = (datetime.now(timezone.utc) + timedelta(seconds=INTERVAL_SEC)).isoformat()
        await asyncio.sleep(INTERVAL_SEC)


def start_keep_warm_scheduler():
    asyncio.ensure_future(_loop())
    logger.info("[keep-warm] scheduler task created")


def _admin(request: Request) -> dict:
    from helpers.session_auth import actor_rank
    actor = getattr(request.state, "auth_user", None) or {}
    if actor_rank(actor) < 1000:
        raise HTTPException(status_code=403, detail="Admins only")
    return actor


@router.get("/status")
async def keep_warm_status(request: Request):
    _admin(request)
    from routes.sales_dashboard import dashboard as dash
    return {**_state, "interval_sec": INTERVAL_SEC, "url": _self_url() or None, "targets": await warm_targets(),
            "cache_entries": len(dash._V2_CACHE), "warm_entries": len(dash._V2_WARM_KEYS)}


@router.post("/run-now")
async def keep_warm_run_now(request: Request):
    _admin(request)
    return await run_keep_warm()
