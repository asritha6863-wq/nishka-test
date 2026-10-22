"""pt.395 — Customer-data access policy shared by CRM and Scheme Customers.

Two concepts:
 - STORE HEAD (`users.customer_store_head = True` + `crm_branches = [store]`): a store director who may
   only VIEW their own store's customers (CRM Contacts + Scheme Customers), and only through a filter
   (due today / due in 7 days / overdue / birthday / VIP / search …). No upload, import, clear, edit or
   delete; exports carry only the filtered rows. Overrides any wider director / zonal scope.
 - UPLOADERS (`app_settings {key: customer_data_uploaders}`): the only people (besides admins) who may
   load customer data — the CRM customer import and the POS scheme Installment Report.
"""
from typing import Optional, Set

from database import db
from helpers.branch_scope import normalize_branch

STORE_HEAD_FLAG = "customer_store_head"
UPLOADERS_KEY = "customer_data_uploaders"
DEFAULT_UPLOADERS = ["007", "107", "081", "192"]
_ADMIN_ROLES = {"superadmin", "admin"}


async def get_uploaders() -> list:
    doc = await db.app_settings.find_one({"key": UPLOADERS_KEY}, {"_id": 0, "ids": 1})
    return list(doc["ids"]) if doc and isinstance(doc.get("ids"), list) else list(DEFAULT_UPLOADERS)


async def set_uploaders(ids: list, by: str) -> list:
    from datetime import datetime, timezone
    clean = sorted({str(i).strip() for i in ids if str(i).strip()})
    await db.app_settings.update_one({"key": UPLOADERS_KEY}, {"$set": {"ids": clean, "updated_by": by, "updated_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    return clean


def _is_admin(u: dict) -> bool:
    return bool(u) and (u.get("is_admin") is True or str(u.get("role") or "").lower() in _ADMIN_ROLES)


async def can_upload_customer_data(u: dict) -> bool:
    """Admins always; otherwise only the configured uploaders. Store heads never."""
    if not u:
        return False
    if _is_admin(u):
        return True
    eid = str(u.get("employee_id") or "")
    if not eid:
        return False
    if await is_store_head(eid):
        return False
    return eid in await get_uploaders()


async def _user(eid: str) -> dict:
    if not eid:
        return {}
    return await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, STORE_HEAD_FLAG: 1, "crm_branches": 1, "is_admin": 1, "role": 1}) or {}


async def is_store_head(eid: str) -> bool:
    u = await _user(eid)
    return bool(u.get(STORE_HEAD_FLAG)) and not _is_admin(u)


async def store_head_branches(eid: str) -> Optional[Set[str]]:
    """The store head's customer store(s) as a normalised set, or None when the user is not a store head."""
    u = await _user(eid)
    if not u.get(STORE_HEAD_FLAG) or _is_admin(u):
        return None
    return {normalize_branch(b) for b in (u.get("crm_branches") or []) if b and normalize_branch(b)}


async def uploader_names() -> list:
    ids = await get_uploaders()
    users = {u["employee_id"]: u.get("name") or "" async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1})}
    return [{"employee_id": i, "name": users.get(i, "")} for i in ids]


ACCESS_LOG = "customer_access_log"


def log_customer_access(me: dict, module: str, action: str, stores, filters: dict, rows: int, total: int, store_head: bool) -> None:
    """pt.396 — audit trail: who viewed / exported which FILTERED customer list (store heads + store-scoped staff).
    Fire-and-forget so the list endpoints never wait on the log write."""
    import asyncio
    from datetime import datetime, timezone
    doc = {"at": datetime.now(timezone.utc).isoformat(), "employee_id": str(me.get("employee_id") or ""), "name": me.get("name") or "",
           "role": str(me.get("role") or ""), "module": module, "action": action, "stores": sorted(stores or []),
           "filters": {k: v for k, v in (filters or {}).items() if v not in (None, "", False)}, "rows": int(rows or 0), "total": int(total or 0),
           "store_head": bool(store_head)}
    try:
        asyncio.ensure_future(db[ACCESS_LOG].insert_one(doc))  # motor returns a Future — ensure_future accepts both
    except RuntimeError:
        pass
