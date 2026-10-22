"""pt.395 — who may load customer data (CRM import + Scheme Installment Report) and the caller's own
customer-data access summary. Read by the Scheme Customers + CRM portal pages; edited by admins."""
from fastapi import APIRouter, Body, HTTPException, Request

from database import db
from helpers.customer_access import (STORE_HEAD_FLAG, _is_admin, can_upload_customer_data, is_store_head, set_uploaders, store_head_branches,
                                     uploader_names)
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api/customer-data", tags=["customer-data"])
# portal.html: these roles see every module when their portal_access list is EMPTY (director is NOT one of them)
ROLE_BASED_PORTAL_ROLES = {"hr", "coo", "chairman", "superadmin", "it", "md"}


@router.get("/uploaders")
async def list_uploaders(request: Request):
    me = current_actor(request)
    eid = str(me.get("employee_id") or "")
    sh = await store_head_branches(eid)
    return {"uploaders": await uploader_names(), "can_upload": await can_upload_customer_data(me), "can_manage": _is_admin(me),
            "store_head": sh is not None, "store_branches": sorted(sh) if sh else []}


@router.put("/uploaders")
async def save_uploaders(request: Request, body: dict = Body(...)):
    me = current_actor(request)
    if not _is_admin(me):
        raise HTTPException(status_code=403, detail="Only an admin can change who uploads customer data")
    ids = body.get("ids") or []
    if not isinstance(ids, list):
        raise HTTPException(status_code=400, detail="ids must be a list of employee IDs")
    ids = [str(i).strip() for i in ids if str(i).strip()]
    found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1})}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=400, detail="Unknown employee ID(s): " + ", ".join(missing))
    heads = [i for i in ids if await is_store_head(i)]
    if heads:
        raise HTTPException(status_code=400, detail="Store heads are view-only and cannot be uploaders: " + ", ".join(heads))
    saved = await set_uploaders(ids, str(me.get("employee_id") or ""))
    # uploaders need the two portal modules to reach the upload controls — never shrink a role-based (empty-list) executive
    async for u in db.users.find({"employee_id": {"$in": saved}, STORE_HEAD_FLAG: {"$ne": True}}, {"_id": 0, "employee_id": 1, "role": 1, "portal_access": 1}):
        pa = list(u.get("portal_access") or [])
        if pa or str(u.get("role") or "").lower() not in ROLE_BASED_PORTAL_ROLES:
            await db.users.update_one({"employee_id": u["employee_id"]}, {"$addToSet": {"portal_access": {"$each": ["crm-admin", "scheme-customers"]}}})
    return {"uploaders": await uploader_names()}
