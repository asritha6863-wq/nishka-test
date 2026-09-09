"""
Trusted Devices — biometric quick-login registry (pt.66).

Every device that turns on biometric (Face ID / Fingerprint) quick sign-in
registers itself here so staff can SEE all their trusted devices and REVOKE any
of them (e.g. a lost phone) from their Profile screen. A revoke is enforced on
that device's NEXT biometric sign-in: POST /check returns trusted:false, and the
app wipes the local biometric enrolment and asks for a password instead.

Design notes:
- Writes are POST (never DELETE) so they are NOT blocked by SAFETY_MODE in preview.
- Token-less, like the rest of Nishka One — the caller passes their own employee_id.
- Legacy grandfathering: users who enabled biometric BEFORE this feature have no
  device record; /check auto-registers an unknown device (trusted:true) so nobody
  is locked out. A REVOKED device keeps its record (active:false) → still blocked,
  so remote revoke stays meaningful.
"""
from fastapi import APIRouter, HTTPException, Body, Query, Request
from datetime import datetime, timezone
import uuid
import secrets
import logging

from database import db
from helpers.session_auth import actor_id, hash_device_secret

router = APIRouter(prefix="/api/trusted-devices", tags=["Trusted Devices"])
logger = logging.getLogger(__name__)

COL = "trusted_devices"
ADMIN_ROLES = {"superadmin", "hr", "coo", "md", "chairman", "it"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(doc: dict) -> dict:
    doc.pop("_id", None)
    doc.pop("secret_hash", None)
    return doc


async def _register(employee_id: str, device_id: str, device_name: str,
                    platform: str, os_version: str) -> dict:
    """Upsert a device for an employee and (re)activate it. Idempotent."""
    now = _now_iso()
    existing = await db[COL].find_one({"employee_id": employee_id, "device_id": device_id})
    if existing:
        upd = {
            "device_name": device_name or existing.get("device_name") or "Unknown device",
            "platform": platform or existing.get("platform") or "",
            "os_version": os_version or existing.get("os_version") or "",
            "active": True,
            "last_used_at": now,
            "revoked_at": None,
            "revoked_by": None,
        }
        await db[COL].update_one({"_id": existing["_id"]}, {"$set": upd})
        existing.update(upd)
        return _clean(existing)
    doc = {
        "id": str(uuid.uuid4()),
        "employee_id": employee_id,
        "device_id": device_id,
        "device_name": device_name or "Unknown device",
        "platform": platform or "",
        "os_version": os_version or "",
        "active": True,
        "enabled_at": now,
        "last_used_at": now,
        "revoked_at": None,
        "revoked_by": None,
    }
    await db[COL].insert_one(dict(doc))
    return doc


@router.post("/register")
async def register_device(payload: dict = Body(...), request: Request = None):
    """Called when a device turns on biometric quick sign-in. Only the signed-in
    user may enrol their own device. Returns a one-time `device_secret` the app
    must keep in the OS secure store — it is what /api/auth/device-login checks."""
    employee_id = (payload.get("employee_id") or "").strip()
    device_id = (payload.get("device_id") or "").strip()
    if not employee_id or not device_id:
        raise HTTPException(400, "employee_id and device_id are required")
    if actor_id(request) != employee_id:
        raise HTTPException(403, "You can only enrol your own device")
    dev = await _register(
        employee_id, device_id,
        (payload.get("device_name") or "").strip(),
        (payload.get("platform") or "").strip(),
        (payload.get("os_version") or "").strip(),
    )
    device_secret = secrets.token_urlsafe(32)
    await db[COL].update_one(
        {"employee_id": employee_id, "device_id": device_id},
        {"$set": {"secret_hash": hash_device_secret(device_secret), "secret_rotated_at": _now_iso()}},
    )
    dev.pop("secret_hash", None)
    return {"success": True, "device": dev, "device_secret": device_secret}


@router.get("/list")
async def list_devices(employee_id: str = Query(...)):
    """List an employee's ACTIVE trusted devices, most-recently-used first."""
    eid = (employee_id or "").strip()
    if not eid:
        raise HTTPException(400, "employee_id is required")
    rows = []
    async for d in db[COL].find({"employee_id": eid, "active": True}).sort("last_used_at", -1):
        rows.append(_clean(d))
    return {"devices": rows, "count": len(rows)}


@router.post("/revoke")
async def revoke_device(payload: dict = Body(...)):
    """Turn off biometric quick sign-in for one device. Self-service; a
    cross-user revoke requires an admin/HR/exec caller."""
    employee_id = (payload.get("employee_id") or "").strip()
    device_id = (payload.get("device_id") or "").strip()
    requester_id = (payload.get("requester_id") or "").strip() or employee_id
    if not employee_id or not device_id:
        raise HTTPException(400, "employee_id and device_id are required")
    if requester_id != employee_id:
        u = await db.users.find_one({"employee_id": requester_id}, {"_id": 0, "role": 1, "is_admin": 1})
        if not u or not (u.get("is_admin") or (u.get("role") in ADMIN_ROLES)):
            raise HTTPException(403, "You can only revoke your own devices.")
    res = await db[COL].update_one(
        {"employee_id": employee_id, "device_id": device_id, "active": True},
        {"$set": {"active": False, "revoked_at": _now_iso(), "revoked_by": requester_id}},
    )
    return {"success": True, "revoked": res.modified_count}


@router.post("/check")
async def check_device(payload: dict = Body(...)):
    """Called on biometric sign-in. Returns trusted:false ONLY if this device was
    explicitly revoked (record exists but active:false). Unknown devices are
    grandfathered in + registered so nobody is locked out."""
    employee_id = (payload.get("employee_id") or "").strip()
    device_id = (payload.get("device_id") or "").strip()
    if not employee_id or not device_id:
        raise HTTPException(400, "employee_id and device_id are required")
    rec = await db[COL].find_one({"employee_id": employee_id, "device_id": device_id})
    if rec is None:
        dev = await _register(
            employee_id, device_id,
            (payload.get("device_name") or "").strip(),
            (payload.get("platform") or "").strip(),
            (payload.get("os_version") or "").strip(),
        )
        return {"trusted": True, "reason": "grandfathered", "device": dev}
    if not rec.get("active"):
        return {"trusted": False, "reason": "revoked"}
    await db[COL].update_one({"_id": rec["_id"]}, {"$set": {"last_used_at": _now_iso()}})
    return {"trusted": True, "reason": "active"}


@router.get("/admin-list")
async def admin_list_devices(employee_id: str = Query(...), requester_id: str = Query(...)):
    """HR / SuperAdmin: view any staff member's trusted devices for offboarding.
    Revoke uses the existing POST /revoke (which already allows admin cross-user)."""
    eid = (employee_id or "").strip()
    rid = (requester_id or "").strip()
    if not eid or not rid:
        raise HTTPException(400, "employee_id and requester_id are required")
    u = await db.users.find_one({"employee_id": rid}, {"_id": 0, "role": 1, "is_admin": 1})
    if not u or not (u.get("is_admin") or (u.get("role") in ADMIN_ROLES)):
        raise HTTPException(403, "Access denied. HR / SuperAdmin role required.")
    target = await db.users.find_one(
        {"employee_id": eid},
        {"_id": 0, "name": 1, "employee_id": 1, "role": 1, "branch": 1, "active": 1},
    )
    active, revoked = [], []
    async for d in db[COL].find({"employee_id": eid}).sort("last_used_at", -1):
        (active if d.get("active") else revoked).append(_clean(d))
    return {
        "employee": target,
        "devices": active,
        "revoked": revoked,
        "active_count": len(active),
        "revoked_count": len(revoked),
    }


@router.post("/revoke-all")
async def revoke_all(payload: dict = Body(...)):
    """HR / SuperAdmin: revoke ALL of an employee's active devices in one click
    (offboarding). Cross-user bulk action, so admin-only."""
    employee_id = (payload.get("employee_id") or "").strip()
    requester_id = (payload.get("requester_id") or "").strip()
    if not employee_id or not requester_id:
        raise HTTPException(400, "employee_id and requester_id are required")
    u = await db.users.find_one({"employee_id": requester_id}, {"_id": 0, "role": 1, "is_admin": 1})
    if not u or not (u.get("is_admin") or (u.get("role") in ADMIN_ROLES)):
        raise HTTPException(403, "Access denied. HR / SuperAdmin role required.")
    res = await db[COL].update_many(
        {"employee_id": employee_id, "active": True},
        {"$set": {"active": False, "revoked_at": _now_iso(), "revoked_by": requester_id}},
    )
    return {"success": True, "revoked": res.modified_count}
