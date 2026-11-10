"""pt.452 — Transfers. When a staff member's store changes (Employee edit, app profile, staff import) their Manager
and Director become the NEW store's Branch-Management heads — never the old store's. A store with no head set
leaves the field blank (the Reporting hierarchy check flags it). The new heads are told on WhatsApp; audited."""
import logging
from typing import Optional

from database import db
from helpers.branch_scope import normalize_branch

logger = logging.getLogger(__name__)

SENIOR_ROLES = {"director", "cluster_director", "zonal_director", "coo", "md", "chairman", "hr", "superadmin", "hod"}


def expected_heads(branch: str, employee_id: str, role: str, leaders: dict) -> dict:
    """{manager_id, director_id} a store staff member should carry. Head Office reporting is department-based, so
    only the Director is derived there; a person is never their own head."""
    heads = leaders.get(branch) or {}
    out: dict = {}
    d = heads.get("director")
    out["director_id"] = d if d and d != employee_id else None
    if branch and branch != "HO":
        m = heads.get("manager")
        out["manager_id"] = m if m and m != employee_id else None
    return out

async def fill_blank_heads(employee_ids: Optional[list] = None) -> list:
    """pt.497 — store staff with no Director / Manager of their own take the store's Branch-Management heads (the store
    manager reports to the store director). Values already set are never changed; Head Office, leadership, QA skipped."""
    from datetime import datetime, timezone
    from helpers.alert_routing import active_ids, branch_leaders
    blank = [None, ""]
    q = {"is_active": {"$ne": False}, "status": {"$ne": "inactive"}, "is_test_account": {"$ne": True},
         "role": {"$nin": list(SENIOR_ROLES)},
         "$or": [{"director_id": {"$in": blank}}, {"manager_id": {"$in": blank}}]}
    if employee_ids is not None:
        q["employee_id"] = {"$in": [str(e) for e in employee_ids if e]}
    leaders = await branch_leaders(fresh=True)
    live = await active_ids({v for lead in leaders.values() for v in lead.values()})
    leaders = {b: {k: (v if v in live else None) for k, v in lead.items()} for b, lead in leaders.items()}
    filled = []
    async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "branch": 1, "role": 1,
                                     "director_id": 1, "manager_id": 1}):
        store = normalize_branch(u.get("branch_id") or u.get("branch") or "")
        if not store or store == "HO":
            continue
        eid = str(u.get("employee_id") or "")
        heads = expected_heads(store, eid, (u.get("role") or "").lower(), leaders)
        if not heads.get("manager_id") and (leaders.get(store) or {}).get("manager") == eid:
            heads["manager_id"] = heads.get("director_id")
        setv = {k: v for k, v in heads.items() if v and not str(u.get(k) or "").strip()}
        if not setv:
            continue
        await db.users.update_one({"employee_id": eid}, {"$set": {**setv, "updated_at": datetime.now(timezone.utc).isoformat()}})
        filled.append({"employee_id": eid, "name": u.get("name") or eid, "store": store, **setv})
    if filled:
        from routes.users import _bump_users_cache  # lazy: routes.users imports this module
        _bump_users_cache()
        try:
            from helpers.audit import log_audit
            await log_audit(employee_id="system", action="heads_auto_filled", details="Filled from store (Branches): " + "; ".join(
                f"{f['employee_id']} {f['store']} director {f.get('director_id') or '—'} manager {f.get('manager_id') or '—'}" for f in filled[:40]))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"heads auto-fill audit failed: {e}")
    return filled




async def plan_transfer(existing: dict, new_branch: Optional[str], explicit: Optional[dict] = None) -> Optional[dict]:
    """None when the store did not change (or the person is senior leadership); otherwise what to set.
    A head deliberately picked in the same save (a value different from before) wins over the store default."""
    role = (existing.get("role") or "").lower()
    if role in SENIOR_ROLES:
        return None
    old = normalize_branch(existing.get("branch_id") or "") or (existing.get("branch_id") or "")
    new = normalize_branch(new_branch or "") or (new_branch or "")
    if not new or new == old:
        return None
    from helpers.alert_routing import branch_leaders
    leaders = await branch_leaders(fresh=True)
    eid = str(existing.get("employee_id") or "")
    setv = expected_heads(new, eid, role, leaders)
    for k in ("manager_id", "director_id"):
        v = (explicit or {}).get(k)
        if v and str(v) != str(existing.get(k) or ""):
            setv[k] = str(v)
    return {"employee_id": eid, "name": existing.get("name") or eid, "from": old or "—", "to": new, "set": setv,
            "prev": {"manager_id": existing.get("manager_id"), "director_id": existing.get("director_id")}}


async def announce_transfer(plan: dict, actor: str = "", source: str = "employee edit") -> dict:
    """Audit row + WhatsApp to the new Manager and Director (their alert preferences apply)."""
    from helpers.audit import log_audit
    setv = plan["set"]
    prev = plan["prev"]
    detail = (f"Transfer: {plan['name']} ({plan['employee_id']}) {plan['from']} → {plan['to']} via {source}; "
              f"manager {prev.get('manager_id') or '—'} → {setv.get('manager_id', prev.get('manager_id')) or '—'}, "
              f"director {prev.get('director_id') or '—'} → {setv.get('director_id', prev.get('director_id')) or '—'}")
    try:
        await log_audit(employee_id=actor or plan["employee_id"], action="transfer", details=detail)
    except Exception as e:  # noqa: BLE001
        logger.warning("[transfer] audit failed: %s", e)
    told = []
    for key, label in (("manager_id", "Manager"), ("director_id", "Director")):
        head = setv.get(key)
        if not head or head == plan["employee_id"]:
            continue
        text = (f"Transfer: {plan['name']} ({plan['employee_id']}) has moved from {plan['from']} to {plan['to']} and now "
                f"reports to you as the store {label}. Please check their duty roster and targets. - Nishka One")
        if await _wa(head, text):
            told.append(head)
    try:
        from routes.sales_dashboard.targets import _PR_CACHE
        _PR_CACHE.clear()
    except Exception:  # noqa: BLE001
        pass
    return {"told": told, "detail": detail}


async def _wa(eid: str, text: str) -> bool:
    try:
        from routes.otp_auth import _choose_otp_mobile
        from routes.whatsapp_service import send_whatsapp_text
        u = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "password": 0})
        mob, _ch = _choose_otp_mobile(u) if u else (None, None)
        if not mob:
            return False
        res = await send_whatsapp_text(mob, text, context={"employee_id": eid, "kind": "transfer_in", "module": "employees"})
        return bool((res or {}).get("success"))
    except Exception as e:  # noqa: BLE001
        logger.warning("[transfer] whatsapp to %s failed: %s", eid, e)
        return False
