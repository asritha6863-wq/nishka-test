"""pt.224 — Bulk "missing info" reminders.

From a gap filter on the Employee list (missing Official Mobile / Email /
Passport-expiry / Visa-expiry), HR can fire one nudge that reaches:
  1. STAFF — via a SMART channel (missing mobile → email them; missing email →
     WhatsApp them; passport/visa gaps → both their email + WhatsApp).
  2. Their MANAGER / branch head — a per-manager summary of which of their
     team members are missing what.
  3. HR — one consolidated summary of everyone affected.

`/preview` returns the exact plan WITHOUT sending. `/send` performs the sends;
it defaults to dry_run=true, and SAFETY_MODE preview pods suppress delivery at
the shared send chokepoints regardless — so no preview pod can message real staff.
"""
import logging
from typing import Optional, List, Dict
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Body
from pydantic import BaseModel

from database import db
from helpers.email_settings import get_settings, normalize_phone_intl
from routes.email_service import send_email
from routes.whatsapp_service import send_whatsapp_text

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/staff-reminders", tags=["Staff Reminders"])

GAP_LABEL = {
    "mobile": "Official Mobile number",
    "email": "Official Email address",
    "passport": "Passport expiry date",
    "visa": "Visa expiry date",
}
VALID_GAPS = set(GAP_LABEL.keys())


def _email_of(u: dict) -> str:
    em = (u.get("work_email") or u.get("email") or "").strip()
    return em if "@" in em else ""


def _mobile_of(u: dict) -> str:
    return normalize_phone_intl(u.get("official_mobile") or u.get("personal_mobile") or u.get("mobile_number") or "") or ""


def _is_missing(u: dict, gap: str) -> bool:
    if gap == "mobile":
        return not (u.get("official_mobile") and str(u.get("official_mobile")).strip())
    if gap == "email":
        return not _email_of(u)
    if gap == "passport":
        return not (u.get("passport_expiry") and str(u.get("passport_expiry")).strip())
    if gap == "visa":
        return not (u.get("visa_expiry") and str(u.get("visa_expiry")).strip())
    return False


def _resolve_manager(u: dict, umap: dict, bmap: dict) -> Optional[dict]:
    eid = u.get("employee_id")
    mid = u.get("manager_id")
    if mid and mid in umap and mid != eid:
        return umap[mid]
    b = bmap.get(u.get("branch_id")) or {}
    meta = b.get("metadata") or {}
    for cand in [meta.get("manager_id"), meta.get("director_id"), u.get("director_id")]:
        if cand and cand in umap and cand != eid:
            return umap[cand]
    return None


def _staff_message(name: str, label: str) -> str:
    return (f"Hi {name}, this is Nishka HR. We don't have your {label} on file yet. "
            f"Please share it with HR at your earliest convenience so we can keep your "
            f"records complete. Thank you.")


def _staff_email_html(name: str, label: str) -> str:
    return f"""<div style="font-family:Arial,sans-serif;max-width:560px;margin:0 auto">
      <div style="background:#1a1a2e;color:#fff;padding:18px;border-radius:10px 10px 0 0">
        <h2 style="margin:0">Nishka One · HR</h2></div>
      <div style="background:#fff;padding:22px;border:1px solid #e5e7eb;border-top:none;border-radius:0 0 10px 10px">
        <p>Hi {name},</p>
        <p>Our records are missing your <b>{label}</b>. Please share it with HR at your
        earliest convenience so we can keep your profile complete and reachable.</p>
        <p style="color:#6B7280;font-size:12px;margin-top:18px">Sent automatically by Nishka One HR.</p>
      </div></div>"""


async def _recent_nudged(gap: str, cooldown_hours: float) -> Dict[str, str]:
    """pt.227 — {employee_id: most-recent ISO 'at'} for staff already nudged for
    THIS gap within the cooldown window, so we don't nudge the same person twice."""
    if not cooldown_hours or cooldown_hours <= 0:
        return {}
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=cooldown_hours)).isoformat()
    recent: Dict[str, str] = {}
    async for doc in db.staff_reminder_log.find(
        {"gap": gap, "at": {"$gte": cutoff}}, {"_id": 0, "nudged_ids": 1, "at": 1}
    ):
        at = doc.get("at") or ""
        for eid in (doc.get("nudged_ids") or []):
            if eid and (eid not in recent or at > recent[eid]):
                recent[eid] = at
    return recent


async def _build_plan(gap: str, cooldown_hours: Optional[float] = None) -> dict:
    proj = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1,
            "manager_id": 1, "director_id": 1, "work_email": 1, "email": 1,
            "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1,
            "passport_expiry": 1, "visa_expiry": 1, "is_active": 1}
    users = await db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, proj).to_list(3000)
    umap = {u.get("employee_id"): u for u in users if u.get("employee_id")}
    branches = await db.branches.find({}, {"_id": 0}).to_list(500)
    bmap = {b.get("branch_id"): b for b in branches}
    label = GAP_LABEL[gap]

    affected = [u for u in users if _is_missing(u, gap)]
    staff_reachable, unreachable = [], []
    manager_groups: Dict[str, dict] = {}

    for u in affected:
        eid = u.get("employee_id")
        name = u.get("name") or eid
        email, mobile = _email_of(u), _mobile_of(u)
        chans = []
        if gap == "mobile":
            if email:
                chans.append({"channel": "email", "target": email})
        elif gap == "email":
            if mobile:
                chans.append({"channel": "whatsapp", "target": mobile})
        else:  # passport / visa → both channels they own
            if email:
                chans.append({"channel": "email", "target": email})
            if mobile:
                chans.append({"channel": "whatsapp", "target": mobile})
        if chans:
            staff_reachable.append({"employee_id": eid, "name": name, "channels": chans})
        else:
            reason = ("no email on file" if gap == "mobile"
                      else "no mobile on file" if gap == "email"
                      else "no email or mobile on file")
            unreachable.append({"employee_id": eid, "name": name, "reason": reason})
        mgr = _resolve_manager(u, umap, bmap)
        if mgr:
            mk = mgr.get("employee_id")
            g = manager_groups.setdefault(mk, {
                "manager_id": mk, "manager_name": mgr.get("name") or mk,
                "email": _email_of(mgr), "mobile": _mobile_of(mgr), "reports": []})
            g["reports"].append(f"{name} ({eid})")

    # pt.227 — skip staff already nudged for THIS gap within the cooldown window.
    skipped_cooldown = []
    recent = await _recent_nudged(gap, cooldown_hours) if cooldown_hours else {}
    if recent:
        now = datetime.now(timezone.utc)
        kept = []
        for s in staff_reachable:
            last = recent.get(s["employee_id"])
            if last:
                try:
                    hours_ago = round((now - datetime.fromisoformat(last)).total_seconds() / 3600, 1)
                except Exception:
                    hours_ago = None
                skipped_cooldown.append({"employee_id": s["employee_id"], "name": s["name"], "hours_ago": hours_ago})
            else:
                kept.append(s)
        staff_reachable = kept

    settings = await get_settings()
    hr_emails = []
    dr = settings.get("default_recipient")
    if dr:
        hr_emails.append(dr)
    for e in (settings.get("escalation_recipients") or []):
        if e and e not in hr_emails:
            hr_emails.append(e)

    return {
        "gap": gap, "label": label,
        "affected_count": len(affected),
        "staff_reachable": staff_reachable,
        "unreachable": unreachable,
        "skipped_cooldown": skipped_cooldown,
        "cooldown_hours": cooldown_hours,
        "manager_summaries": list(manager_groups.values()),
        "hr_recipients": hr_emails,
    }


class ReminderReq(BaseModel):
    gap: str
    dry_run: bool = True
    cooldown_hours: Optional[float] = None


@router.post("/missing-info/preview")
async def preview(req: ReminderReq):
    if req.gap not in VALID_GAPS:
        return {"error": f"invalid gap '{req.gap}'", "valid": sorted(VALID_GAPS)}
    plan = await _build_plan(req.gap, req.cooldown_hours)
    plan["totals"] = {
        "staff_reachable": len(plan["staff_reachable"]),
        "staff_unreachable": len(plan["unreachable"]),
        "skipped_cooldown": len(plan["skipped_cooldown"]),
        "managers": len(plan["manager_summaries"]),
        "hr_recipients": len(plan["hr_recipients"]),
    }
    return plan


@router.post("/missing-info/send")
async def send(req: ReminderReq):
    if req.gap not in VALID_GAPS:
        return {"error": f"invalid gap '{req.gap}'", "valid": sorted(VALID_GAPS)}
    plan = await _build_plan(req.gap, req.cooldown_hours)
    label = plan["label"]
    results = {"staff": {"email": 0, "whatsapp": 0, "suppressed": 0, "failed": 0},
               "managers": {"sent": 0, "suppressed": 0, "failed": 0},
               "hr": {"sent": 0, "suppressed": 0, "failed": 0}}

    if req.dry_run:
        return {"dry_run": True, "gap": req.gap, "label": label,
                "would_message": {
                    "staff_reachable": len(plan["staff_reachable"]),
                    "staff_unreachable": len(plan["unreachable"]),
                    "skipped_cooldown": len(plan["skipped_cooldown"]),
                    "managers": len(plan["manager_summaries"]),
                    "hr_recipients": len(plan["hr_recipients"]),
                },
                "note": "dry_run=true — nothing sent. Call again with dry_run=false to send.",
                "plan": plan}

    # STAFF (smart channel)
    for s in plan["staff_reachable"]:
        for ch in s["channels"]:
            try:
                if ch["channel"] == "email":
                    r = await send_email([ch["target"]], f"Nishka HR — please share your {label}",
                                         _staff_email_html(s["name"], label))
                    if r.get("success"):
                        results["staff"]["email"] += 1
                    elif r.get("suppressed"):
                        results["staff"]["suppressed"] += 1
                    else:
                        results["staff"]["failed"] += 1
                else:
                    r = await send_whatsapp_text(ch["target"], _staff_message(s["name"], label))
                    if r.get("success"):
                        results["staff"]["whatsapp"] += 1
                    elif r.get("suppressed"):
                        results["staff"]["suppressed"] += 1
                    else:
                        results["staff"]["failed"] += 1
            except Exception as e:
                logger.warning(f"[reminder] staff send failed: {e}")
                results["staff"]["failed"] += 1

    # MANAGERS (per-manager summary)
    for m in plan["manager_summaries"]:
        who = ", ".join(m["reports"])
        text = (f"Nishka HR: {len(m['reports'])} of your team {'is' if len(m['reports'])==1 else 'are'} "
                f"missing their {label} — {who}. Please ask them to submit it to HR.")
        html = (f"<div style='font-family:Arial,sans-serif'><p>Hi {m['manager_name']},</p>"
                f"<p>The following team member(s) are missing their <b>{label}</b>:</p>"
                f"<ul>{''.join('<li>'+r+'</li>' for r in m['reports'])}</ul>"
                f"<p>Please remind them to submit it to HR. Thank you.</p></div>")
        any_ok = any_supp = False
        if m.get("email"):
            r = await send_email([m["email"]], f"Nishka HR — team members missing {label}", html)
            any_ok = any_ok or r.get("success"); any_supp = any_supp or r.get("suppressed")
        if m.get("mobile"):
            r = await send_whatsapp_text(m["mobile"], text)
            any_ok = any_ok or r.get("success"); any_supp = any_supp or r.get("suppressed")
        if any_ok:
            results["managers"]["sent"] += 1
        elif any_supp:
            results["managers"]["suppressed"] += 1
        elif m.get("email") or m.get("mobile"):
            results["managers"]["failed"] += 1

    # HR consolidated summary
    if plan["hr_recipients"]:
        names = [s["name"] for s in plan["staff_reachable"]] + [u["name"] for u in plan["unreachable"]]
        html = (f"<div style='font-family:Arial,sans-serif'><h3>Missing {label}</h3>"
                f"<p>{plan['affected_count']} active staff are missing their {label}.</p>"
                f"<ul>{''.join('<li>'+n+'</li>' for n in names)}</ul>"
                f"<p style='color:#B91C1C'>Unreachable directly ({len(plan['unreachable'])}): "
                f"{', '.join(u['name'] for u in plan['unreachable']) or '—'}</p></div>")
        r = await send_email(plan["hr_recipients"], f"Nishka HR — {plan['affected_count']} staff missing {label}", html)
        if r.get("success"):
            results["hr"]["sent"] += 1
        elif r.get("suppressed"):
            results["hr"]["suppressed"] += 1
        else:
            results["hr"]["failed"] += 1

    await db.staff_reminder_log.insert_one({
        "gap": req.gap, "label": label, "affected": plan["affected_count"],
        "nudged_ids": [s["employee_id"] for s in plan["staff_reachable"]],
        "skipped_cooldown": len(plan["skipped_cooldown"]),
        "cooldown_hours": req.cooldown_hours,
        "results": results, "at": datetime.now(timezone.utc).isoformat()})
    return {"dry_run": False, "gap": req.gap, "label": label,
            "affected_count": plan["affected_count"],
            "skipped_cooldown": len(plan["skipped_cooldown"]),
            "results": results}


@router.get("/history")
async def history(limit: int = 50):
    """Recent bulk-reminder sends so HR can see who was nudged for what and when."""
    docs = await db.staff_reminder_log.find({}, {"_id": 0}).sort("at", -1).limit(min(max(limit, 1), 200)).to_list(200)
    return {"count": len(docs), "history": docs}
