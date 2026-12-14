"""pt.285 — Recurring (monthly) bills: one-tap 'repeat last month's bill' templates + a reminder on the 1st to the requester."""
import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-recurring"])
UAE = timedelta(hours=4)
LIVE = {"$nin": ["cancelled", "rejected"]}
REMINDER_KIND = "recurring_reminder"


def _month(dt: Optional[datetime] = None) -> str:
    return ((dt or datetime.now(timezone.utc)) + UAE).strftime("%Y-%m")


def _key(pr: dict) -> str:
    b = pr.get("bill") or {}
    return f"{(b.get('supplier_id') or b.get('supplier_name') or '').strip().lower()}|{(pr.get('category_id') or '')}|{(pr.get('branch') or '')}"


def _template(last: dict, raised: Optional[dict]) -> dict:
    b = last.get("bill") or {}
    return {"template_id": last["pr_id"], "key": _key(last), "number": last.get("number"), "branch": last.get("branch"), "request_type": "bill",
            "supplier_id": b.get("supplier_id"), "supplier_name": b.get("supplier_name"), "amount_incl_vat": b.get("amount_incl_vat"), "vat_amount": b.get("vat_amount"), "currency": last.get("currency") or "AED",   # pt.555
            "description": b.get("description") or (last.get("lines") or [{}])[0].get("description") or "", "category_id": last.get("category_id"), "category_name": last.get("category_name"),
            "for_department": last.get("for_department") or "", "justification": last.get("justification") or "", "priority": last.get("priority") or "normal",
            "last_bill_no": b.get("bill_no"), "last_bill_date": b.get("bill_date"), "last_month": str(last.get("created_at") or "")[:7], "last_status": last.get("status"),
            "requested_by": last.get("requested_by"),
            "raised_this_month": bool(raised), "raised_number": (raised or {}).get("number"), "raised_pr_id": (raised or {}).get("pr_id"), "raised_status": (raised or {}).get("status")}


async def templates_for(employee_id: Optional[str], month: Optional[str] = None) -> list:
    """Latest recurring bill per (supplier, category, store) — for one requester, or everyone when employee_id is None."""
    month = month or _month()
    q = {"request_type": "bill", "recurring": "monthly", "status": LIVE}
    if employee_id:
        q["requested_by.employee_id"] = str(employee_id)
    latest: dict = {}
    async for pr in db.proc_requisitions.find(q, {"_id": 0, "history": 0, "approvals": 0, "attachments": 0}).sort("created_at", -1):
        latest.setdefault(_key(pr), pr)
    from routes import procurement_subscriptions as subs   # pt.645 — a bill now listed under Subscriptions is raised / reminded from there
    covered = await subs.covered_keys()
    out = []
    for key, last in latest.items():
        b = last.get("bill") or {}
        if subs._key(b.get("supplier_name"), last.get("category_id"), last.get("branch")) in covered:
            continue
        rq = {"request_type": "bill", "status": LIVE, "created_at": {"$regex": f"^{month}"}, "branch": last.get("branch"), "category_id": last.get("category_id"),
              "$or": [{"bill.supplier_id": b.get("supplier_id")}] if b.get("supplier_id") else [{"bill.supplier_name": {"$regex": f"^{_re_escape(b.get('supplier_name') or '')}$", "$options": "i"}}]}
        raised = await db.proc_requisitions.find_one(rq, {"_id": 0, "pr_id": 1, "number": 1, "status": 1})
        out.append(_template(last, raised))
    out.sort(key=lambda t: (t["raised_this_month"], -(t["amount_incl_vat"] or 0)))
    return out


def _re_escape(s: str) -> str:
    import re
    return re.escape(s)


# ─────────────────────────────── routes ───────────────────────────────
@router.get("/recurring-bills")
async def recurring_bills(request: Request, all: bool = False):
    """My monthly bills (or everyone's for procurement/finance/admin with all=1) and whether this month's request exists yet."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    who = None if (all and (caps["procurement"] or caps["finance"] or caps["admin"])) else str(actor.get("employee_id"))
    rows = await templates_for(who)
    return {"month": _month(), "templates": rows, "due": [t for t in rows if not t["raised_this_month"]]}


class RunIn(BaseModel):
    dry_run: Optional[bool] = False


@router.post("/recurring/run-now")
async def recurring_run_now(body: RunIn, request: Request):
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not (caps["admin"] or caps["procurement"] or caps["finance"]):
        raise HTTPException(status_code=403, detail="Only procurement, finance or admin can run the reminder")
    return await run_recurring_reminders(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


# ─────────────────────────────── reminder job (1st of the month, UAE) ───────────────────────────────
async def run_recurring_reminders(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    from routes import procurement_alerts as alerts
    from routes.procurement import get_settings
    now = datetime.now(timezone.utc)
    today = (now + UAE).date()
    month = _month(now)
    if not force and today.day != 1:
        return {"skipped": "not the 1st", "today": today.isoformat()}
    settings = await get_settings()
    if settings.get("recurring_reminders_enabled") is False and not force:
        return {"skipped": "disabled"}
    templates = [t for t in await templates_for(None, month) if not t["raised_this_month"]]
    results = []
    for t in templates:
        rq = t.get("requested_by") or {}
        already = await db[alerts.NOTIFY_LOG].find_one({"kind": REMINDER_KIND, "pr_id": t["template_id"], "month": month})
        base = {"template_id": t["template_id"], "supplier": t["supplier_name"], "amount": t["amount_incl_vat"], "requester": rq.get("name"), "branch": t["branch"]}
        if already and not dry_run:
            results.append({**base, "skipped": "already reminded this month"})
            continue
        person = await alerts.requester_contact({"requested_by": rq})
        if not person:
            results.append({**base, "skipped": "requester inactive"})
            continue
        if dry_run:
            results.append({**base, "would_notify": {"employee_id": person["employee_id"], "name": person["name"], "has_mobile": bool(person.get("mobile")), "has_email": bool(person.get("email"))}})
            continue
        link = f"{alerts._base_url()}/api/portal?page=procurement&route=/requisitions/new?type=bill%26repeat={t['template_id']}"
        wa = (f"🔁 Monthly bill due · {t['supplier_name']} · {alerts._money(t['amount_incl_vat'], t.get('currency'))} | {t['category_name'] or ''}{(' · for ' + t['for_department']) if t.get('for_department') else ''} · {t['branch']}"
              f" | Last month you raised {t['number']}. Raise this month's bill in one tap: {link}")
        html = alerts._html(f"Monthly bill due — {t['supplier_name']}", f"Hi {alerts._first(rq.get('name'))}, it's the 1st — last month you raised {t['number']} for {t['supplier_name']} ({alerts._money(t['amount_incl_vat'], t.get('currency'))}). Tap below to raise this month's bill with everything pre-filled; just add the new bill number, date and attach the bill.",
                            [("Supplier", t["supplier_name"] or "—"), ("Usual amount", alerts._money(t["amount_incl_vat"], t.get("currency"))), ("Category", t["category_name"] or "—"), ("Store", t["branch"] or "—"), ("For department", t.get("for_department") or "—")],
                            "Raise this month's bill", link, "#0F6E9E")
        pseudo = {"pr_id": t["template_id"], "number": t["number"], "branch": t["branch"], "status": "recurring"}
        rows = await alerts._dispatch(kind=REMINDER_KIND, pr=pseudo, people=[person], wa_text=wa, subject=f"[Nishka One] 🔁 Monthly bill due — {t['supplier_name']}", html=html, settings=settings,
                                      notif_title=f"Monthly bill due · {t['supplier_name']}"[:80], notif_type="proc_recurring_reminder", stage="recurring")
        await db[alerts.NOTIFY_LOG].update_one({"kind": REMINDER_KIND, "pr_id": t["template_id"], "month": {"$exists": False}}, {"$set": {"month": month}})
        results.append({**base, "sent": rows})
    out = {"month": month, "templates_due": len(templates), "sent": sum(1 for r in results if r.get("sent") is not None), "dry_run": dry_run, "results": results, "ran_at": now.isoformat(), "by": requested_by or "scheduler"}
    if not dry_run:
        await db.proc_settings.update_one({"key": "main"}, {"$set": {"recurring_last_run": {"at": now.isoformat(), "month": month, "due": len(templates), "sent": out["sent"], "by": requested_by or "scheduler"}}}, upsert=True)
    return out
