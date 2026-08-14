"""Security — screenshot-attempt detection & logging (pt.150).

Web/OS screenshots (PrintScreen, phone screenshots, Snipping Tool) cannot be
truly blocked by a browser. This module records the attempts the client CAN
detect (PrintScreen, print/save shortcuts, right-click/copy, and — on native
mobile via expo-screen-capture — real screenshot events) so admins get a log +
notification, and exposes an admin toggle to turn the protection on/off.
"""
from fastapi import APIRouter, HTTPException, Query, Request
from datetime import datetime, timezone, timedelta
from database import db

router = APIRouter(prefix="/api/security", tags=["Security"])

EVENTS_COL = "security_events"
SETTINGS_COL = "settings"
_CFG_KEY = "screenshot_protection"


def _now_iso():
    return (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat()


async def _is_admin(employee_id: str) -> bool:
    if not employee_id:
        return False
    u = await db["users"].find_one({"employee_id": str(employee_id)}, {"_id": 0, "is_admin": 1, "role": 1})
    return bool(u and (u.get("is_admin") or str(u.get("role", "")).lower() in ("superadmin", "admin")))


@router.get("/config")
async def get_security_config():
    """Whether screenshot protection is on (drives client-side detection)."""
    doc = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    return {"screenshot_protection_enabled": doc.get("enabled", True),
            "blur_on_detect": doc.get("blur_on_detect", True),
            "watermark": doc.get("watermark", True)}


@router.put("/config")
async def set_security_config(data: dict):
    if not await _is_admin(str(data.get("employee_id") or "")):
        raise HTTPException(status_code=403, detail="Only admins can change security settings")
    upd = {"key": _CFG_KEY, "updated_at": _now_iso()}
    for k in ("enabled", "blur_on_detect", "watermark"):
        if k in data:
            upd[k] = bool(data[k])
    await db[SETTINGS_COL].update_one({"key": _CFG_KEY}, {"$set": upd}, upsert=True)
    doc = await db[SETTINGS_COL].find_one({"key": _CFG_KEY}, {"_id": 0}) or {}
    return {"success": True, "screenshot_protection_enabled": doc.get("enabled", True),
            "blur_on_detect": doc.get("blur_on_detect", True), "watermark": doc.get("watermark", True)}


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
    return {"logged": True}


@router.get("/screenshot-attempts")
async def list_screenshot_attempts(employee_id: str = Query(...), limit: int = Query(100)):
    """Admin — recent screenshot attempts (for the notification / audit view)."""
    if not await _is_admin(employee_id):
        raise HTTPException(status_code=403, detail="Only admins can view security events")
    rows = await db[EVENTS_COL].find({"type": "screenshot_attempt"}, {"_id": 0}).sort("at", -1).limit(min(limit, 500)).to_list(min(limit, 500))
    # unseen count in the last 24h helps the admin badge
    day_ago = (datetime.now(timezone.utc) + timedelta(hours=4) - timedelta(days=1)).isoformat()
    recent = [r for r in rows if (r.get("at") or "") >= day_ago]
    return {"attempts": rows, "total": len(rows), "last_24h": len(recent)}
