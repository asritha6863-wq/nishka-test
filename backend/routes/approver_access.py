"""pt.559 — Permission Center warning: people who must approve or act in Procurement but cannot open it (Procurement unticked by hand in
Employee Overrides), with what they approve, the requests waiting on them now, and a one-tap 'Give Procurement access' (admins)."""
from collections import defaultdict
import asyncio

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.permissions import verify_permission
from routes.permissions import _require_admin, log_permission_change

router = APIRouter(prefix="/api/approver-access", tags=["approver-access"])
SETTINGS_ROLES = {"finance_ids": "Finance approver", "md_ids": "MD approval", "budget_ids": "Budget approver", "operations_ids": "Operations approver",
                  "procurement_ids": "Procurement team", "issue_ids": "HO store issues", "payer_ids": "Pays suppliers", "pay_approver_ids": "Approves payments",
                  "quote_scanner_ids": "Scans quotations", "supplier_editor_ids": "Edits suppliers", "po_date_editor_ids": "Back-dates POs"}
STAGE_KEY = {"pending_line_manager": "line_manager_ids", "pending_cluster_head": "cluster_head_ids", "pending_tech_validation": "tech_validator_ids",
             "pending_category_head": "category_owner_ids", "pending_budget": "budget_approver_ids"}


async def _reasons() -> dict:
    """{employee_id: [what they approve / do in Procurement]}"""
    from helpers.org import build_department_head_map
    from routes.procurement import get_settings
    why = defaultdict(list)
    s, cats, brs, hods, staff = await asyncio.gather(
        get_settings(), db.proc_categories.find({"is_active": {"$ne": False}}, {"_id": 0, "name": 1, "owner_ids": 1, "validator_ids": 1, "po_issuer_ids": 1}).to_list(500),
        db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1, "name": 1, "manager_id": 1, "director_id": 1}).to_list(300),
        build_department_head_map(auto_infer=False),   # the Budget step uses the Departments master HOD only
        db.users.find({"is_active": {"$ne": False}, "manager_id": {"$nin": [None, ""]}}, {"_id": 0, "manager_id": 1}).to_list(5000))
    for k, label in SETTINGS_ROLES.items():
        for x in s.get(k) or []:
            why[str(x)].append(label)
    for c in cats:
        for k, label in (("owner_ids", "Category head"), ("validator_ids", "Technical check"), ("po_issuer_ids", "Raises POs")):
            for x in c.get(k) or []:
                why[str(x)].append(f"{label} — {c.get('name')}")
    for b in brs:
        for k, label in (("manager_id", "Store head"), ("director_id", "Store director")):
            if b.get(k):
                why[str(b[k])].append(f"{label} — {b.get('branch_id') or b.get('name')}")
    for d, h in (hods or {}).items():
        if h:
            why[str(h)].append(f"Department head — {str(d).title()}")
    team = defaultdict(int)
    for u in staff:
        team[str(u["manager_id"])] += 1
    for e, n in team.items():
        why[e].append(f"Line manager of {n} staff")
    return why


async def _waiting() -> dict:
    """{employee_id: [requests waiting on them right now]}"""
    from routes.procurement import _stage_label
    out = defaultdict(list)
    async for pr in db.proc_requisitions.find({"status": {"$in": list(STAGE_KEY)}}, {"_id": 0, "pr_id": 1, "number": 1, "status": 1, **{v: 1 for v in STAGE_KEY.values()}}):
        for e in pr.get(STAGE_KEY[pr["status"]]) or []:
            out[str(e)].append({"pr_id": pr["pr_id"], "number": pr.get("number"), "stage": _stage_label(pr["status"])})
    return out


async def _blocked_by(eid: str) -> str:
    o = await db.user_rbac_overrides.find_one({"employee_id": eid}, {"_id": 0, "locked": 1, "permissions.procurement": 1})
    if o and "procurement" in (o.get("permissions") or {}):
        return "Procurement unticked in Employee Overrides" + (" (locked to ticked modules)" if o.get("locked") else "")
    return "No Procurement access"


@router.get("")
async def list_blocked(request: Request, include_test: bool = False):
    _require_admin(request)
    return await _blocked_rows(include_test)


@router.post("/{employee_id}/grant")
async def grant(employee_id: str, request: Request):
    actor = _require_admin(request)
    u = await db.users.find_one({"employee_id": employee_id, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found or not active")
    if await verify_permission(employee_id, "procurement", "view"):
        return {"success": True, "already": True, "employee_id": employee_id}
    o = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0, "permissions.procurement": 1}) or {}
    old = list((o.get("permissions") or {}).get("procurement") or [])
    acts = sorted({*old, "view"})
    from datetime import datetime, timezone
    by = str(actor.get("employee_id") or "superadmin")
    await db.user_rbac_overrides.update_one({"employee_id": employee_id}, {"$set": {"employee_id": employee_id, "permissions.procurement": acts, "updated_by": by,
                                                                                    "updated_at": datetime.now(timezone.utc).isoformat()}, "$setOnInsert": {"locked": False}}, upsert=True)
    await log_permission_change("rbac_override_set", "employee", employee_id, by, {"action": "Procurement access given from the approver warning (Permission Center)"},
                                before={"procurement": old}, after={"procurement": acts})
    return {"success": True, "employee_id": employee_id, "name": u.get("name"), "procurement": acts, "ok": await verify_permission(employee_id, "procurement", "view")}


# ── pt.560 — weekly summary (Monday 10:00 UAE, routes/scheduled_jobs) → Javeed WhatsApp + in-app, admins in-app + e-mail ──
def _weekly_text(rows: list) -> tuple:
    waiting = sum(len(r["waiting"]) for r in rows)
    head = f"🔒 Weekly check · {len(rows)} approver{'s' if len(rows) != 1 else ''} cannot open Procurement" + (f" · {waiting} request{'s' if waiting != 1 else ''} waiting on them" if waiting else "")
    lines = [f"• {r.get('name') or r['employee_id']} ({r['employee_id']}) — {', '.join(r['reasons'][:3]) or 'approver'}" + (f" · waiting: {', '.join(w['number'] for w in r['waiting'][:4])}" if r["waiting"] else "") for r in rows[:15]]
    more = [f"… and {len(rows) - 15} more"] if len(rows) > 15 else []
    return head, "\n".join(lines + more + ["Fix: admin portal → Permission Center → 'Give Procurement access' next to each name."])


async def run_weekly_report(dry_run: bool = False) -> dict:
    import html as _html
    from helpers import admin_alerts
    from routes.procurement_alerts import _html as mail_html, app_url
    rows = (await _blocked_rows())["rows"]
    if not rows:
        return {"skipped": "every approver can open Procurement", "count": 0}
    head, body = _weekly_text(rows)
    if dry_run:
        return {"dry_run": True, "count": len(rows), "title": head, "text": body, "recipients": [p["employee_id"] for p in await admin_alerts._people(False)]}
    html = mail_html("Approvers who cannot open Procurement", _html.escape(head), [(_html.escape(f"{r.get('name') or ''} ({r['employee_id']})"), _html.escape(
        "; ".join(r["reasons"][:4]) + (f" — waiting: {', '.join(w['number'] for w in r['waiting'][:6])}" if r["waiting"] else "") + f" · {r['blocked_by']}")) for r in rows[:40]],
        "Open Permission Center", f"{app_url()}/api/portal", "#B45309")
    sent = await admin_alerts.send(kind="approver_access_weekly", title=head, message=body, wa_text=f"{head}\n{body}", subject=f"[Nishka One] {head}", html=html)
    return {"count": len(rows), "sent": len(sent)}


async def _blocked_rows(include_test: bool = False) -> dict:
    """The warning list (also used by the weekly summary, which has no request)."""
    from helpers.permissions import is_full_access
    from routes.procurement import _access_sets, has_module_access
    why, waiting, _sets = await asyncio.gather(_reasons(), _waiting(), _access_sets())
    ids = list(set(why) | set(waiting))
    ovr = {o["employee_id"] async for o in db.user_rbac_overrides.find({"employee_id": {"$in": ids}, "permissions.procurement": {"$exists": True}}, {"_id": 0, "employee_id": 1})}
    rows = []
    async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}, **({} if include_test else {"is_test_account": {"$ne": True}})},
                                 {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1, "designation": 1, "is_admin": 1}):
        eid = str(u["employee_id"])
        if is_full_access(eid, u.get("role") or "") or (eid not in ovr and (u.get("is_admin") or await has_module_access(u))):
            continue
        if await verify_permission(eid, "procurement", "view"):
            continue
        u.pop("is_admin", None)
        rows.append({**u, "reasons": list(dict.fromkeys(why.get(eid) or [])), "waiting": waiting.get(eid) or [], "blocked_by": await _blocked_by(eid)})
    rows.sort(key=lambda r: (-len(r["waiting"]), str(r.get("name") or "")))
    return {"rows": rows, "count": len(rows), "waiting_requests": sum(len(r["waiting"]) for r in rows)}


@router.post("/weekly/run")
async def weekly_run(request: Request, dry_run: bool = True):
    """Admins: preview (default) or send the weekly summary now."""
    _require_admin(request)
    return await run_weekly_report(dry_run=dry_run)
