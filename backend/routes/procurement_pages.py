"""pt.564 — who sees which Procurement page. Every page has a default group (by job); an admin can give any person their own
ticked list (Procurement Settings → Page access, or Permission Center → Employee Overrides). A person's own list is complete:
exactly the ticked pages. Admins (SuperAdmin / 007) always see every page. The sensitive pages are also refused by the API."""
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

router = APIRouter(prefix="/api/procurement", tags=["procurement-pages"])
COLL = "proc_page_access"

GROUPS = {
    "everyone": "Everyone with Procurement",
    "procurement": "Procurement team",
    "proc_fin": "Procurement + Finance",
    "payments": "Accounts, Finance head, Procurement",
    "import": "Procurement, Finance, MD, jewellery category heads",
    "quote": "Procurement + named quote scanners",
    "backdate": "Finance + PO-date editors",
    "admin": "Admins only",
}
PAGES = [
    ("/", "Dashboard", "everyone"), ("/approvals", "Approvals", "everyone"), ("/requisitions", "Requisitions", "everyone"),
    ("/purchase-orders", "Purchase Orders", "everyone"), ("/import-pos", "Import POs", "import"), ("/quote-scan", "Scan quotation → PO", "quote"),
    ("/grns", "Goods Receipts", "everyone"), ("/invoices", "Supplier Invoices", "everyone"), ("/payments-board", "Paid vs unpaid", "payments"),
    ("/payments-calendar", "Payment calendar", "payments"), ("/payment-board", "Payment board", "payments"), ("/suppliers", "Suppliers", "everyone"), ("/subscriptions", "Subscriptions", "everyone"), ("/inventory", "Inventory", "procurement"),
    ("/back-dated", "Back-dated POs", "backdate"), ("/holds", "Reorder Holds", "proc_fin"), ("/audit", "Audit Trail", "admin"),
    ("/erp-guide", "JewelStep API Guide", "admin"), ("/settings", "Settings", "admin"), ("/my-signature", "My signature", "everyone"),
]
ROUTES = [p[0] for p in PAGES]
LABELS = {p[0]: p[1] for p in PAGES}


async def _groups(actor: dict, caps: dict, settings: dict) -> dict:
    from routes.procurement import _board_ok, can_back_date_report
    from routes.procurement_import_dash import can_see, jewellery_owner_cats
    adm = caps["admin"]
    return {"everyone": True, "procurement": adm or caps["procurement"], "proc_fin": adm or caps["procurement"] or caps["finance"],
            "payments": _board_ok(actor, caps, settings), "import": can_see(caps, await jewellery_owner_cats(str(actor.get("employee_id") or ""))),
            "quote": bool(caps["quote_scanner"]), "backdate": bool(can_back_date_report(actor, caps)), "admin": adm}


async def job_pages(actor: dict, caps: dict, settings: dict) -> List[str]:
    g = await _groups(actor, caps, settings)
    return [r for r, _l, grp in PAGES if g[grp]]


async def own_list(eid: str) -> Optional[List[str]]:
    d = await db[COLL].find_one({"employee_id": str(eid)}, {"_id": 0, "pages": 1})
    return [r for r in ROUTES if r in d["pages"]] if d and isinstance(d.get("pages"), list) else None


async def allowed_pages(actor: dict, caps: dict, settings: dict) -> List[str]:
    if caps["admin"]:
        return list(ROUTES)
    own = await own_list(str(actor.get("employee_id") or ""))
    return own if own is not None else await job_pages(actor, caps, settings)


async def page_ok(actor: dict, caps: dict, settings: dict, *routes: str) -> bool:
    pages = await allowed_pages(actor, caps, settings)
    return any(r in pages for r in routes)


async def require_page(actor: dict, caps: dict, settings: dict, route: str) -> None:
    if not await page_ok(actor, caps, settings, route):
        raise HTTPException(status_code=403, detail=f"“{LABELS.get(route, route)}” is not open for you — ask an admin (Procurement → Settings → Page access, or Permission Center)")


async def _admin(request: Request) -> tuple:
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Only admins can change who sees which Procurement page")
    return actor, settings


@router.get("/page-access")
async def page_access_overview(request: Request):
    await _admin(request)
    rows = await db[COLL].find({"pages": {"$type": "array"}}, {"_id": 0}).sort("at", -1).to_list(500)
    names = {u["employee_id"]: u for u in await db.users.find({"employee_id": {"$in": [r["employee_id"] for r in rows]}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1}).to_list(500)}
    return {"pages": [{"route": r, "label": lb, "group": g, "group_label": GROUPS[g]} for r, lb, g in PAGES],
            "people": [{"employee_id": r["employee_id"], "name": (names.get(r["employee_id"]) or {}).get("name") or r["employee_id"], "role": (names.get(r["employee_id"]) or {}).get("role"),
                        "pages": [p for p in ROUTES if p in r["pages"]], "by": r.get("by"), "at": r.get("at")} for r in rows]}


async def _person(eid: str) -> dict:
    from routes.procurement import scoped_actor
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1, "is_admin": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    from helpers.permissions import verify_permission
    actor, settings, caps = await scoped_actor(dict(u))
    own = await own_list(eid)
    has_module = await verify_permission(str(eid), "procurement", "view")   # the pages only matter once Procurement itself is open for them
    job = await job_pages(actor, caps, settings)
    return {"employee_id": u["employee_id"], "name": u.get("name") or "", "role": u.get("role"), "is_admin": bool(caps["admin"]), "has_module": bool(has_module),
            "job_pages": job, "own_pages": own, "pages": list(ROUTES) if caps["admin"] else (own if own is not None else job),
            "catalog": [{"route": r, "label": lb, "group": g, "group_label": GROUPS[g]} for r, lb, g in PAGES]}


@router.get("/page-access/{employee_id}")
async def page_access_person(employee_id: str, request: Request):
    await _admin(request)
    return await _person(employee_id)


class PagesIn(BaseModel):
    pages: Optional[List[str]] = None   # None → back to the job's default pages


@router.put("/page-access/{employee_id}")
async def set_page_access(employee_id: str, body: PagesIn, request: Request):
    from routes.procurement import _audit, _who
    actor, _s = await _admin(request)
    who = await _person(employee_id)
    pages = None if body.pages is None else [r for r in ROUTES if r in body.pages]
    await db[COLL].update_one({"employee_id": str(employee_id)}, {"$set": {"employee_id": str(employee_id), "pages": pages, "by": _who(actor),
                                                                          "at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    note = "back to the job's default pages" if pages is None else f"own list: {', '.join(LABELS[r] for r in pages) or 'no pages'}"
    await _audit(actor, "page_access_set", "user", str(employee_id), who["name"], note, "HO")
    return await _person(employee_id)
