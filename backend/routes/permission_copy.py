"""pt.601 — Permission Center → Employee overrides → "Copy access from…": a new joiner gets a colleague's rights in one click.
Copies (each part can be unticked): module ticks (incl. lock), portal modules, Procurement pages, the Procurement / Travel team lists
the colleague is on (approval-authority lists unticked by default) and Procurement request-viewer categories. Stores / customer
access are never copied, nor is "Who can open Travel settings". Admin only; audited in the permission audit log."""
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

router = APIRouter(prefix="/api", tags=["Permissions"])

PROC_LISTS = {
    "procurement_ids": "Procurement team", "supplier_editor_ids": "Can add / edit suppliers", "quote_scanner_ids": "Quote scanners (scan only)",
    "payer_ids": "Supplier payment maker (Accounts)", "pay_fyi_ids": "Accounts team — told when a payment is asked",
    "unasked_digest_ids": "Monday summary — issued POs nobody asked to pay", "late_pay_ids": "Late payments — daily list", "issue_ids": "HO store issuers",
    "aging_cc_ids": "Reminder escalation contacts", "digest_ids": "Procurement digest recipients", "own_requests_only_ids": "See only their own requests & POs",
    "po_date_editor_ids": "Can set a back-dated PO date",
    "budget_ids": "Budget Controller", "operations_ids": "Operations Head (Procurement)", "finance_ids": "Finance approvers",
    "pay_approver_ids": "Supplier payment approver (Finance head)", "md_ids": "Managing Director (final approval)", "senior_signer_ids": "Chairman / MD on PO signatures",
}
PROC_AUTHORITY = {"budget_ids", "operations_ids", "finance_ids", "pay_approver_ids", "md_ids", "senior_signer_ids", "po_date_editor_ids"}
TRAVEL_LISTS = {"travel_desk_ids": "Travel desk", "accounts_ids": "Travel Accounts — bill verification", "digest_recipient_ids": "Travel spend digest",
                "hotel_reply_alert_ids": "Hotel & agency reply WhatsApp", "operations_head_ids": "Travel Operations Head", "finance_head_ids": "Travel Finance head"}
TRAVEL_AUTHORITY = {"operations_head_ids", "finance_head_ids"}


async def _person(eid: str) -> dict:
    from helpers.permissions import is_full_access
    u = await db.users.find_one({"employee_id": str(eid).strip()}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "portal_access": 1, "is_active": 1})
    if not u:
        raise HTTPException(status_code=404, detail=f"No employee with ID {eid}")
    u["top"] = (u.get("role") or "").lower() == "superadmin" or u.get("is_admin") is True or is_full_access(u["employee_id"], (u.get("role") or "").lower())
    return u


async def _plan(src: dict, dst: dict) -> dict:
    from routes.permissions import get_user_rbac
    from routes.procurement import get_settings as proc_settings
    from routes.procurement_pages import LABELS, own_list
    from routes.travel import get_settings as travel_settings
    if src["employee_id"] == dst["employee_id"]:
        raise HTTPException(status_code=400, detail="Pick a different colleague to copy from")
    if src["top"]:
        raise HTTPException(status_code=400, detail=f"{src.get('name')} is an admin / owner account — their access cannot be copied. Pick a colleague in the same job.")
    if dst["top"]:
        raise HTTPException(status_code=400, detail=f"{dst.get('name')} is an admin / owner account — nothing to copy")
    rb = await get_user_rbac(src["employee_id"])
    mods = sorted(k for k, v in (rb.get("effective_permissions") or {}).items() if "view" in (v or []))
    ps, ts = await proc_settings(), await travel_settings()
    s, d = src["employee_id"], dst["employee_id"]
    lists = [{"id": f"procurement:{k}", "label": lb, "authority": k in PROC_AUTHORITY, "already": d in [str(x) for x in ps.get(k) or []]}
             for k, lb in PROC_LISTS.items() if s in [str(x) for x in ps.get(k) or []]]
    lists += [{"id": f"travel:{k}", "label": lb, "authority": k in TRAVEL_AUTHORITY, "already": d in [str(x) for x in ts.get(k) or []]}
              for k, lb in TRAVEL_LISTS.items() if s in [str(x) for x in ts.get(k) or []]]
    cats = [c for c, ids in (ps.get("request_viewers") or {}).items() if s in [str(x) for x in ids or []]]
    cat_names = {c["category_id"]: c.get("name") or c["category_id"] async for c in db.proc_categories.find({"category_id": {"$in": cats}}, {"_id": 0, "category_id": 1, "name": 1})}
    own = await own_list(s)
    return {"from": {k: src.get(k) for k in ("employee_id", "name", "role")}, "to": {k: dst.get(k) for k in ("employee_id", "name", "role")},
            "modules": {"keys": mods, "locked": bool(rb.get("locked")), "preset": rb.get("preset"), "effective": rb.get("effective_permissions") or {}},
            "portal": list(src.get("portal_access") or []), "target_portal": list(dst.get("portal_access") or []),
            "proc_pages": {"mode": "own" if own is not None else "job", "pages": [LABELS[r] for r in own] if own is not None else [], "routes": own},
            "lists": lists, "categories": [{"id": c, "name": cat_names.get(c, c)} for c in cats]}


def _admin(request: Request) -> dict:
    from routes.permissions import _require_admin
    return _require_admin(request)


@router.get("/permission-copy/preview")
async def copy_preview(from_id: str, to_id: str, request: Request):
    _admin(request)
    p = await _plan(await _person(from_id), await _person(to_id))
    p["modules"].pop("effective", None)
    p["proc_pages"].pop("routes", None)
    return p


class CopyIn(BaseModel):
    from_id: str
    to_id: str
    modules: bool = True
    portal: bool = True
    proc_pages: bool = True
    lists: List[str] = []
    categories: bool = True
    note: Optional[str] = None


@router.post("/permission-copy")
async def copy_access(body: CopyIn, request: Request):
    from datetime import datetime, timezone
    from routes.permissions import UserRbacOverride, log_permission_change, update_user_rbac
    from routes.procurement import SETTINGS_KEY, _audit, get_settings as proc_settings
    from routes.procurement_pages import COLL as PAGES
    from routes.travel import SETTINGS_COLL, get_settings as travel_settings
    actor = _admin(request)
    by = str(actor.get("employee_id") or "admin")
    src, dst = await _person(body.from_id), await _person(body.to_id)
    plan = await _plan(src, dst)
    d, done = dst["employee_id"], []
    if body.modules:
        m = plan["modules"]
        await update_user_rbac(d, UserRbacOverride(permissions=m["effective"], lock=m["locked"], preset=m["preset"] if m["locked"] else None), updated_by=by, request=request)
        done.append(f"{len(m['keys'])} modules & sub-pages{' (locked)' if m['locked'] else ' (the ones that match the role default keep following the role, like the colleague)'}")
    if body.portal:
        await db.users.update_one({"employee_id": d}, {"$set": {"portal_access": plan["portal"]}})
        done.append(f"portal modules ({len(plan['portal'])})" if plan["portal"] else "portal modules: role-based")
    now = datetime.now(timezone.utc)
    if body.proc_pages:
        await db[PAGES].update_one({"employee_id": d}, {"$set": {"employee_id": d, "pages": plan["proc_pages"]["routes"], "by": {"employee_id": by, "name": actor.get("name") or by},
                                                              "at": now.isoformat()}}, upsert=True)
        done.append("Procurement pages: " + ("own list" if plan["proc_pages"]["mode"] == "own" else "job default"))
    allowed = {x["id"] for x in plan["lists"]}
    pick = [x for x in body.lists if x in allowed]
    ps, ts = await proc_settings(), await travel_settings()
    pu, tu = {}, {}
    for x in pick:
        area, k = x.split(":", 1)
        cur = [str(i) for i in ((ps if area == "procurement" else ts).get(k) or [])]
        if d not in cur:
            (pu if area == "procurement" else tu)[k] = cur + [d]
    if body.categories and plan["categories"]:
        rv = {c: [str(i) for i in ids or []] for c, ids in (ps.get("request_viewers") or {}).items()}
        for c in plan["categories"]:
            if d not in rv.get(c["id"], []):
                rv[c["id"]] = rv.get(c["id"], []) + [d]
        pu["request_viewers"] = rv
    if pu:
        await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": {**pu, "updated_at": now, "updated_by": {"employee_id": by, "name": actor.get("name") or by}}}, upsert=True)
    if tu:
        await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": tu}, upsert=True)
    names = [x["label"] for x in plan["lists"] if x["id"] in pick]
    if names:
        done.append("lists: " + ", ".join(names))
    if body.categories and plan["categories"]:
        done.append("request viewer of " + ", ".join(c["name"] for c in plan["categories"]))
    summary = f"Access copied from {src.get('name')} ({src['employee_id']}) to {dst.get('name')} ({d}) — " + ("; ".join(done) or "nothing ticked")
    await log_permission_change("access_copied", "employee", d, by, {"from": src["employee_id"], "copied": done})
    if pu or body.proc_pages:
        await _audit({"employee_id": by, "name": actor.get("name") or by}, "settings_updated", "user", d, dst.get("name") or d, summary, "HO")
    return {"ok": True, "summary": summary, "copied": done}
