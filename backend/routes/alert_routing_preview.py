"""pt.293 — "Who will receive this" preview for every alert / scheduler.

Each resolver mirrors the LIVE send path (same helpers, same settings) so the
list shown on a settings card is exactly who fires. Read-only.
"""
import logging
from typing import Dict, List, Optional, Set

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.alert_routing import COMPANY_WIDE_IDS, active_ids, branch_leaders
from helpers.email_settings import get_settings, get_scheduler, normalize_phone_intl
from helpers.session_auth import actor_rank, current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/alert-routing", tags=["Alert routing preview"])

_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "mobile_number": 1,
         "email": 1, "work_email": 1, "is_active": 1}


async def _people(ids, scope: Optional[Dict[str, str]] = None) -> List[dict]:
    ids = [str(i) for i in ids if i]
    if not ids:
        return []
    out = []
    async for u in db.users.find({"employee_id": {"$in": ids}}, _PROJ):
        if u.get("is_active") is False:
            continue
        out.append({
            "employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "role": u.get("role") or "",
            "branch_id": u.get("branch_id"), "has_phone": bool(normalize_phone_intl(u.get("mobile_number"))),
            "has_email": bool(u.get("work_email") or u.get("email")),
            "scope": (scope or {}).get(u["employee_id"], "all stores"),
        })
    return sorted(out, key=lambda p: (p["scope"] != "all stores", p["name"]))


def _add_scope(scope: Dict[str, str], eid: str, branch: str) -> None:
    scope[eid] = ", ".join(sorted({*(scope[eid].split(", ") if scope.get(eid) else []), branch}))


async def _role_ids(roles) -> Set[str]:
    roles = [str(r).lower() for r in (roles or []) if r]
    if not roles:
        return set()
    return {u["employee_id"] async for u in db.users.find({"role": {"$in": roles}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}


def _channels(cfg: dict, default=("email",)) -> List[str]:
    ch = cfg.get("channels")
    if not isinstance(ch, dict):
        return list(default)
    return [k for k in ("email", "whatsapp") if ch.get(k)]


async def _generic(cfg: dict, note: str = "") -> dict:
    ids = set(str(x) for x in (cfg.get("recipient_employee_ids") or []) if str(x).strip()) | await _role_ids(cfg.get("recipient_roles"))
    return {"people": await _people(ids), "channels": _channels(cfg),
            "extra_emails": [e for e in (cfg.get("recipients") or []) if isinstance(e, str) and "@" in e],
            "extra_phones": [p for p in (cfg.get("whatsapp_recipients") or []) if p],
            "roles": cfg.get("recipient_roles") or [], "note": note}


async def _sales_report(cfg: dict) -> dict:
    from routes.sales_report_scheduler import _resolve_scoped_recipients, publish_manager_ids
    rows = await _resolve_scoped_recipients(cfg)
    scope = {r["employee_id"]: (", ".join(r["branches"]) if r.get("branches") else "all stores") for r in rows if r.get("employee_id")}
    people = await _people([r["employee_id"] for r in rows if r.get("employee_id")], scope)
    return {"people": people, "channels": _channels(cfg, ("whatsapp",)),
            "extra_emails": [r["email"] for r in rows if r.get("email") and not r.get("employee_id")],
            "extra_phones": [r["phone"] for r in rows if r.get("phone") and not r.get("employee_id")],
            "senders": await _people(await publish_manager_ids()),
            "note": "Store directors/managers get ONLY the store(s) they lead in Branch Management; everyone else gets the whole-company report."}


async def _sales_report_nudge(cfg: dict, base: Optional[dict] = None) -> dict:
    base = base or await _sales_report(await get_scheduler("sales_report"))
    esc = await _people(cfg.get("escalation_ids") or ["107", "007"])
    return {"people": [p for p in base["people"] if p["has_phone"]], "channels": ["whatsapp"], "escalation": esc,
            "note": "Today's Daily Sales WhatsApp recipients who still have no read receipt at nudge time; the 21:00 escalation goes to the IDs shown."}


async def _unassigned_director(cfg: dict) -> dict:
    leaders = await branch_leaders()
    scope = {}
    ids: Set[str] = set()
    for b, l in leaders.items():
        if b != "HO" and l.get("director"):
            ids.add(l["director"]); _add_scope(scope, l["director"], b)
    hr = await _role_ids(["hr", "superadmin"])
    return {"people": await _people(ids | hr, scope), "channels": ["in_app", "email"],
            "note": "HR + Super Admin get every store; each store's Director (Branch Management) gets only their store."}


async def _overstock(cfg: dict) -> dict:
    leaders = await branch_leaders()
    scope: Dict[str, str] = {}
    for b, l in leaders.items():
        if b != "HO" and l.get("director"):
            _add_scope(scope, l["director"], b)
    ids = set(scope) | (await _role_ids(["coo"]) if cfg.get("coo_summary", True) else set())
    return {"people": await _people(ids, scope), "channels": ["whatsapp"],
            "note": "Each store's Director gets their store's list; COOs get the all-stores summary."}


async def _template_reminder(cfg: dict) -> dict:
    ids = set(cfg.get("reminder_ids") or ["107"]) | await _role_ids(["coo"])
    return {"people": await _people(ids), "channels": ["whatsapp", "email"], "note": "Reminder IDs + everyone with the COO role."}


async def _target_digest(_cfg: dict) -> dict:
    from routes.reports import get_target_digest_settings
    s = await get_target_digest_settings()
    ids = await active_ids([*(s.get("employee_ids") or []), *COMPANY_WIDE_IDS])
    return {"people": await _people(ids), "channels": ["in_app", "email"], "extra_emails": s.get("recipients") or [],
            "note": "Configured people + Chairman 001 · MD 002 · 007. Inactive accounts are skipped."}


async def _gp_alerts(_cfg: dict) -> dict:
    from routes.reports import get_gp_alert_settings
    s = await get_gp_alert_settings()
    glob = {str(x) for x in (s.get("notify_employee_ids") or [])} | set(COMPANY_WIDE_IDS)
    scope: Dict[str, str] = {}
    ids = set(glob)
    for b, l in (await branch_leaders()).items():
        if b == "HO":
            continue
        for eid in (l.get("director"), l.get("manager")):
            if eid and eid not in glob:
                ids.add(eid); _add_scope(scope, eid, b)
    return {"people": await _people(ids, scope), "channels": ["in_app", "email"], "extra_emails": s.get("recipients") or [],
            "note": "Each store's GP alert → that store's Director + Manager; 001 · 002 · 007 (+ configured people) see every store."}


async def _walk_in_summary(_cfg: dict) -> dict:
    from routes.walk_in_summary import _resolve_coo_recipient_docs, get_summary_settings
    st = await get_summary_settings()
    roles = st.get("recipient_roles") or ["director"]
    scope: Dict[str, str] = {}
    ids: Set[str] = set()
    for b, l in (await branch_leaders()).items():
        if b == "HO":
            continue
        for eid in [l.get("manager")] * ("manager" in roles) + [l.get("director")] * ("director" in roles):
            if eid:
                ids.add(eid); _add_scope(scope, eid, b)
    combined = [d["employee_id"] for d in await _resolve_coo_recipient_docs(st.get("coo") or {})]
    for eid in combined:
        scope[eid] = "all stores (combined)"; ids.add(eid)
    ch = [k for k, v in (st.get("channels") or {"in_app": True}).items() if v]
    return {"people": await _people(ids, scope), "channels": ch, "note": f"Per-store roles: {', '.join(roles)} (Branch Management). Combined report: {', '.join(combined)}."}


SPECIAL = {
    "sales_report": _sales_report,
    "sales_report_nudge": _sales_report_nudge,
    "unassigned_director_reminder": _unassigned_director,
    "overstock_alerts": _overstock,
    "template_drift_reminder": _template_reminder,
    "target_digest": _target_digest,
    "gp_alerts": _gp_alerts,
    "walk_in_summary": _walk_in_summary,
}
GENERIC_NOTES = {
    "hr_expiry_milestones": "People + roles below (e-mail).",
    "weekly_security_digest": "Roles below + the security alert e-mail list.",
    "monthly_security_report": "Roles below (PDF by e-mail).",
    "daily_signin_digest": "People below (e-mail).",
    "document_expiry": "People/roles below; falls back to the default recipient when empty.",
}


@router.get("/preview")
async def preview(request: Request, key: Optional[str] = None):
    """{items: {key: {people[], channels[], note, ...}}} — resolved live, exactly as the senders do."""
    actor = current_actor(request) or {}
    if actor_rank(actor) < 50 and str(actor.get("employee_id")) not in COMPANY_WIDE_IDS:
        raise HTTPException(403, "Leadership only")
    settings = await get_settings()
    cfgs = {s["key"]: s for s in (settings.get("schedulers") or []) if s.get("key")}
    keys = [key] if key else [*cfgs.keys(), "target_digest", "gp_alerts", "walk_in_summary"]
    import asyncio

    async def one(k: str, sales: Optional[dict] = None) -> dict:
        cfg = cfgs.get(k, {})
        try:
            if k == "sales_report_nudge" and sales and not sales.get("error"):
                item = await _sales_report_nudge(cfg, sales)
            else:
                item = await (SPECIAL[k](cfg) if k in SPECIAL else _generic(cfg, GENERIC_NOTES.get(k, "")))
            item["enabled"] = cfg.get("enabled") if k in cfgs else None
            return item
        except Exception as e:
            logger.warning(f"[alert-routing] preview {k} failed: {e}")
            return {"people": [], "channels": [], "error": str(e)}

    others = [k for k in keys if k != "sales_report_nudge"]
    results = await asyncio.gather(*(one(k) for k in others))
    items = dict(zip(others, results))
    if "sales_report_nudge" in keys:
        items["sales_report_nudge"] = await one("sales_report_nudge", items.get("sales_report"))
    return {"items": items}
