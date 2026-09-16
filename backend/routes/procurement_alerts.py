# ruff: noqa: E501
"""pt.276 — Procurement approval notifications + requisition aging alerts.

• notify_stage()      — WhatsApp + e-mail + in-app to the approver(s) of the stage a
                        requisition just entered, with a one-tap portal link.
• notify_requester()  — tells the requester when their PR is approved / rejected /
                        returned / fully approved / PO issued.
• run_aging_check()   — nudges the current approver(s) + requester once per stage when
                        a PR has sat at one stage for more than N UAE working days
                        (Mon–Sat; Sundays excluded). Hourly scheduler, 08:00–20:00 UAE.

WhatsApp goes through routes.whatsapp_service.send_whatsapp_text (approved
`nishka_one_alert` template); e-mail through routes.email_service.send_email. Both are
suppressed automatically on SAFETY_MODE preview pods.
"""
import asyncio
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.email_settings import normalize_phone_intl
from helpers.notifications import create_bulk_notifications
from helpers.org import get_department_head
from helpers.security_alerts import login_alert_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement/aging", tags=["Procurement"])

UAE = timedelta(hours=4)
NOTIFY_LOG = "proc_notify_log"
AGING_LOG = "proc_aging_log"
COO_ROLES = {"coo", "chairman", "md"}
STAGES = ("pending_procurement", "pending_finance", "pending_coo")
STAGE_LABEL = {"pending_procurement": "Procurement review", "pending_finance": "Finance HOD approval", "pending_coo": "COO approval"}
SYSTEM = {"employee_id": "system", "name": "Nishka One"}
AGING_HOURS_UAE = range(8, 21)
_task = None


# ─────────────────────────────── helpers ───────────────────────────────
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _parse(s) -> Optional[datetime]:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _ddmmyyyy(s) -> str:
    d = _parse(s) if s and len(str(s)) > 10 else None
    if d:
        return (d + UAE).strftime("%d/%m/%Y")
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return "—"


def _money(v) -> str:
    return f"AED {float(v or 0):,.2f}"


def _base_url() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def pr_link(pr_id: str) -> str:
    return f"{_base_url()}/api/portal?page=procurement&route=/requisitions/{pr_id}"


def inbox_link() -> str:
    return f"{_base_url()}/api/portal?page=procurement&route=/approvals"


def _first(name: str) -> str:
    return (str(name or "").split() or ["there"])[0].title()


def _lines_brief(pr: dict, n: int = 3) -> str:
    ls = pr.get("lines") or []
    out = "; ".join(f"{l.get('description')} × {float(l.get('qty') or 0):g}{(' ' + l['unit']) if l.get('unit') else ''}" for l in ls[:n])
    return out + (f" (+{len(ls) - n} more)" if len(ls) > n else "")


def working_seconds(start: datetime, end: datetime) -> float:
    """Elapsed seconds between two instants counting Mon–Sat only (UAE calendar)."""
    s, e = start.astimezone(timezone.utc) + UAE, end.astimezone(timezone.utc) + UAE
    if e <= s:
        return 0.0
    total, cur = 0.0, s
    while cur < e:
        nxt = (cur + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        seg_end = min(nxt, e)
        if cur.weekday() != 6:
            total += (seg_end - cur).total_seconds()
        cur = seg_end
    return total


def stage_since(pr: dict) -> Optional[str]:
    """When the PR entered its CURRENT stage (stage_entered_at, else derived from history)."""
    if pr.get("stage_entered_at"):
        return pr["stage_entered_at"]
    st = pr.get("status")
    if st == "pending_procurement":
        return pr.get("submitted_at") or pr.get("updated_at") or pr.get("created_at")
    approved = [a for a in (pr.get("approvals") or []) if a.get("action") == "approved"]
    if approved:
        return approved[-1].get("at")
    return pr.get("submitted_at") or pr.get("updated_at") or pr.get("created_at")


def aging_info(pr: dict, settings: dict, now: Optional[datetime] = None) -> dict:
    """{stage_since, aging_days (working days, 1 dp), is_aging, aging_alerted}."""
    if pr.get("status") not in STAGES:
        return {"stage_since": None, "aging_days": 0.0, "is_aging": False, "aging_alerted": False}
    since_iso = stage_since(pr)
    since = _parse(since_iso)
    if not since:
        return {"stage_since": since_iso, "aging_days": 0.0, "is_aging": False, "aging_alerted": False}
    days = working_seconds(since, now or _now()) / 86400.0
    limit = float(settings.get("aging_working_days") or 2)
    alert = pr.get("aging_alert") or {}
    return {"stage_since": since_iso, "aging_days": round(days, 1), "is_aging": days > limit,
            "aging_alerted": alert.get("stage") == pr.get("status") and alert.get("since") == since_iso}


# ─────────────────────────────── people ───────────────────────────────
_USER_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1, "official_mobile": 1, "mobile_number": 1,
              "personal_mobile": 1, "work_email": 1, "email": 1, "personal_email": 1}
_ACTIVE = {"is_active": {"$ne": False}, "employment_status": {"$nin": ["RESIGNED", "TERMINATED"]}}


async def _contacts(query: dict, active_only: bool = True) -> list:
    out = []
    async for u in db.users.find({**(_ACTIVE if active_only else {}), **query}, _USER_PROJ):
        email, _kind = login_alert_email(u)
        out.append({"employee_id": str(u.get("employee_id")), "name": u.get("name") or "", "role": u.get("role"),
                    "mobile": normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile")),
                    "email": email or None})
    return out


async def stage_approvers(stage: str, settings: dict) -> list:
    """Who can act on a stage — mirrors procurement._caps: explicit Settings lists first,
    then department/HOD inference, then COOs as the fallback."""
    if stage == "pending_procurement":
        ids = [str(x) for x in (settings.get("procurement_ids") or []) if str(x)]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        if not people:
            people = await _contacts({"department": {"$regex": "PROCUREMENT|PURCHAS", "$options": "i"}})
        return people or await _contacts({"role": {"$in": list(COO_ROLES)}})
    if stage == "pending_finance":
        ids = [str(x) for x in (settings.get("finance_ids") or []) if str(x)]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        if not people:
            people = await _contacts({"role": "hod", "department": {"$regex": "FINANCE|ACCOUNT", "$options": "i"}})
        if not people:
            head = await get_department_head("FINANCE & ACCOUNTS")
            people = await _contacts({"employee_id": str(head)}) if head else []
        return people or await _contacts({"role": {"$in": list(COO_ROLES)}})
    if stage == "pending_coo":
        return await _contacts({"role": {"$in": list(COO_ROLES)}})
    return []


async def requester_contact(pr: dict) -> Optional[dict]:
    eid = str((pr.get("requested_by") or {}).get("employee_id") or "")
    people = await _contacts({"employee_id": eid}, active_only=False) if eid else []
    return people[0] if people else None


# ─────────────────────────────── message builders ───────────────────────────────
def _html(title: str, lead: str, rows: list, cta_label: str, cta_url: str, tone: str = "#C04365") -> str:
    trs = "".join(f"<tr><td style='padding:6px 10px;color:#6B7280;font-size:13px;white-space:nowrap'>{k}</td><td style='padding:6px 10px;font-size:13px;font-weight:600;color:#111827'>{v}</td></tr>" for k, v in rows)
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:560px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:{tone};color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">Nishka One · Procurement</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 6px;font-size:18px">{title}</h2>
      <p style="margin:0 0 14px;font-size:14px;color:#374151">{lead}</p>
      <table style="border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:10px">{trs}</table>
      <p style="margin:18px 0 0"><a href="{cta_url}" style="display:inline-block;background:{tone};color:#fff;text-decoration:none;font-weight:700;padding:11px 18px;border-radius:999px;font-size:14px">{cta_label}</a></p>
      <p style="margin:14px 0 0;font-size:11px;color:#9CA3AF">One-tap link — sign in to the Nishka One portal if prompted. Automated notification, please do not reply.</p>
    </div></div></body></html>"""


def _pr_rows(pr: dict) -> list:
    rb = pr.get("requested_by") or {}
    return [("Requisition", pr.get("number", "")), ("Store", pr.get("branch", "")), ("Estimated total", _money(pr.get("est_total"))),
            ("Priority", str(pr.get("priority") or "normal").title()), ("Needed by", _ddmmyyyy(pr.get("needed_by")) if pr.get("needed_by") else "—"),
            ("Requested by", f"{rb.get('name', '')} ({rb.get('employee_id', '')})"), ("Items", _lines_brief(pr, 5) or "—")]


def approver_messages(pr: dict, stage: str, actor: Optional[dict], reason: str) -> tuple:
    rb = pr.get("requested_by") or {}
    label = STAGE_LABEL.get(stage, stage)
    via = f"Forwarded by {actor.get('name')}" if reason == "forwarded" and actor else ("Re-submitted after changes" if reason == "resubmitted" else f"Submitted by {rb.get('name')}")
    wa = (f"🛒 Approval needed · {pr.get('number')} · {pr.get('branch')}\n"
          f"{_money(pr.get('est_total'))} · {str(pr.get('priority') or 'normal').title()} priority"
          + (f" · needed by {_ddmmyyyy(pr['needed_by'])}" if pr.get("needed_by") else "") + "\n"
          f"Items: {_lines_brief(pr)}\n{via}. Waiting for your {label}.\n"
          f"Review & approve: {pr_link(pr['pr_id'])}")
    subject = f"[Nishka One] Approval needed · {pr.get('number')} · {pr.get('branch')} · {_money(pr.get('est_total'))}"
    html = _html(f"{pr.get('number')} needs your {label}", f"{via}. Open the requisition to approve, return it for changes, or reject it.", _pr_rows(pr), "Review & approve", pr_link(pr["pr_id"]))
    return wa, subject, html


def requester_messages(pr: dict, event: str, actor: Optional[dict], note: str) -> tuple:
    who = (actor or {}).get("name") or "the approver"
    num, link = pr.get("number"), pr_link(pr["pr_id"])
    nxt = STAGE_LABEL.get(pr.get("status"), "")
    q = f' — "{note.strip()}"' if (note or "").strip() else ""
    if event == "approved_stage":
        head, lead, tone = f"✅ {num} approved by {who}", f"Now waiting for {nxt}.", "#0F6E9E"
    elif event == "approved_final":
        head, lead, tone = f"🎉 {num} fully approved", "Procurement will now raise the purchase order.", "#16A34A"
    elif event == "rejected":
        head, lead, tone = f"❌ {num} rejected by {who}", f"Reason{q or ': not given'}.", "#DC2626"
    elif event == "returned":
        head, lead, tone = f"↩️ {num} returned for changes by {who}", f"Requested change{q or ''}. Edit the draft and re-submit.", "#B45309"
    elif event == "po_issued":
        head, lead, tone = f"📦 Purchase order {pr.get('po_number') or ''} issued for {num}", f"Supplier: {note or '—'}. Goods will be received against this PO at {pr.get('branch')}.", "#16A34A"
    else:
        head, lead, tone = f"{num} updated", event.replace("_", " "), "#C04365"
    wa = f"{head} · {pr.get('branch')} · {_money(pr.get('est_total'))}\n{lead}\nOpen: {link}"
    subject = f"[Nishka One] {head}"
    return wa, subject, _html(head, lead, _pr_rows(pr), "Open requisition", link, tone)


def aging_messages(pr: dict, info: dict, limit: float) -> tuple:
    label = STAGE_LABEL.get(pr.get("status"), pr.get("status"))
    days = info["aging_days"]
    wa = (f"⏳ Requisition waiting {days:g} working days · {pr.get('number')} · {pr.get('branch')}\n"
          f"{_money(pr.get('est_total'))} · sitting at {label} since {_ddmmyyyy(info['stage_since'])} (limit {limit:g} working days).\n"
          f"Items: {_lines_brief(pr)}\nPlease decide: {pr_link(pr['pr_id'])}")
    subject = f"[Nishka One] ⏳ {pr.get('number')} waiting {days:g} working days at {label}"
    html = _html(f"{pr.get('number')} has been waiting {days:g} working days", f"It has sat at <b>{label}</b> since {_ddmmyyyy(info['stage_since'])} — over the {limit:g}-working-day limit. Please approve, return or reject it.",
                 _pr_rows(pr) + [("Stage", label), ("Waiting", f"{days:g} working days (Mon–Sat)")], "Decide now", pr_link(pr["pr_id"]), "#B45309")
    return wa, subject, html


# ─────────────────────────────── dispatch ───────────────────────────────
async def _dispatch(*, kind: str, pr: dict, people: list, wa_text: str, subject: str, html: str, settings: dict,
                    notif_title: str, notif_type: str, exclude_id: Optional[str] = None, stage: str = "") -> list:
    from routes.whatsapp_service import send_whatsapp_text
    from routes.email_service import send_email
    use_wa = settings.get("notify_whatsapp", True)
    use_em = settings.get("notify_email", True)
    rows, seen = [], set()
    for p in people:
        eid = p.get("employee_id")
        if not eid or eid in seen or eid == exclude_id:
            continue
        seen.add(eid)
        row = {"employee_id": eid, "name": p.get("name"), "whatsapp": None, "email": None}
        if use_wa:
            if p.get("mobile"):
                try:
                    r = await send_whatsapp_text(p["mobile"], wa_text)
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            else:
                row["whatsapp"] = "no mobile"
        if use_em:
            if p.get("email"):
                try:
                    r = await send_email([p["email"]], subject, html)
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            else:
                row["email"] = "no email"
        rows.append(row)
    if rows:
        try:
            await create_bulk_notifications([r["employee_id"] for r in rows], notif_title, wa_text.split("\n")[0], notif_type, reference_type="requisition", reference_id=pr["pr_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[proc-notify] in-app notification failed: %s", e)
    await db[NOTIFY_LOG].insert_one({"log_id": str(uuid.uuid4()), "pr_id": pr["pr_id"], "number": pr.get("number"), "branch": pr.get("branch"), "kind": kind,
                                     "stage": stage or pr.get("status"), "at": _iso(_now()), "recipients": rows, "message": wa_text, "subject": subject})
    return rows


async def notify_stage(pr: dict, stage: str, actor: Optional[dict], settings: dict, reason: str = "submitted") -> list:
    people = await stage_approvers(stage, settings)
    wa, subject, html = approver_messages(pr, stage, actor, reason)
    return await _dispatch(kind="approval_needed", pr=pr, people=people, wa_text=wa, subject=subject, html=html, settings=settings,
                           notif_title=f"Approval needed · {pr.get('number')}", notif_type="proc_approval_needed",
                           exclude_id=str((actor or {}).get("employee_id") or "") or None, stage=stage)


async def notify_requester(pr: dict, event: str, actor: Optional[dict], settings: dict, note: str = "") -> list:
    person = await requester_contact(pr)
    if not person:
        return []
    wa, subject, html = requester_messages(pr, event, actor, note)
    return await _dispatch(kind=f"requester_{event}", pr=pr, people=[person], wa_text=wa, subject=subject, html=html, settings=settings,
                           notif_title=wa.split("\n")[0][:80], notif_type=f"proc_{event}",
                           exclude_id=str((actor or {}).get("employee_id") or "") or None)


async def notify_ready_for_po(pr: dict, actor: Optional[dict], settings: dict) -> list:
    people = await stage_approvers("pending_procurement", settings)
    wa = (f"🧾 Ready for purchase order · {pr.get('number')} · {pr.get('branch')}\n{_money(pr.get('est_total'))} — fully approved"
          + (f" (supplier {pr['selected_supplier_name']})" if pr.get("selected_supplier_name") else "") + f".\nCreate the PO: {pr_link(pr['pr_id'])}")
    subject = f"[Nishka One] {pr.get('number')} fully approved — raise the purchase order"
    html = _html(f"{pr.get('number')} is fully approved", "All approvals are in. Convert the requisition into a purchase order and issue it to the supplier.", _pr_rows(pr), "Create purchase order", pr_link(pr["pr_id"]), "#16A34A")
    return await _dispatch(kind="ready_for_po", pr=pr, people=people, wa_text=wa, subject=subject, html=html, settings=settings,
                           notif_title=f"Ready for PO · {pr.get('number')}", notif_type="proc_ready_for_po",
                           exclude_id=str((actor or {}).get("employee_id") or "") or None, stage="approved")


def kick(coro) -> None:
    """Fire-and-forget so approve/submit responses stay fast; failures are only logged."""
    def _done(t):
        try:
            exc = t.exception()
        except Exception:  # noqa: BLE001
            exc = None
        if exc:
            logger.error("[proc-notify] background notification failed: %s", exc)
    try:
        asyncio.get_running_loop().create_task(coro).add_done_callback(_done)
    except RuntimeError:
        asyncio.ensure_future(coro)


# ─────────────────────────────── aging check ───────────────────────────────
async def run_aging_check(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    from routes.procurement import get_settings
    settings = await get_settings()
    limit = float(settings.get("aging_working_days") or 2)
    if not settings.get("aging_enabled", True) and not force:
        return {"skipped": True, "reason": "disabled", "limit_working_days": limit}
    now = _now()
    checked, results = 0, []
    async for pr in db.proc_requisitions.find({"status": {"$in": list(STAGES)}}, {"_id": 0}):
        checked += 1
        info = aging_info(pr, settings, now)
        if not info["is_aging"]:
            continue
        base = {"pr_id": pr["pr_id"], "number": pr.get("number"), "branch": pr.get("branch"), "stage": pr["status"], "stage_label": STAGE_LABEL.get(pr["status"]),
                "aging_days": info["aging_days"], "stage_since": info["stage_since"], "est_total": pr.get("est_total")}
        if info["aging_alerted"]:
            results.append({**base, "skipped": "already nudged for this stage"})
            continue
        approvers = await stage_approvers(pr["status"], settings)
        requester = await requester_contact(pr)
        if dry_run:
            results.append({**base, "would_notify": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile")), "has_email": bool(p.get("email"))} for p in approvers],
                            "requester": requester and {"employee_id": requester["employee_id"], "name": requester["name"]}})
            continue
        wa, subject, html = aging_messages(pr, info, limit)
        rows = await _dispatch(kind="aging_approver", pr=pr, people=approvers, wa_text=wa, subject=subject, html=html, settings=settings,
                               notif_title=f"⏳ {pr.get('number')} waiting {info['aging_days']:g} working days", notif_type="proc_aging")
        req_rows = []
        if requester:
            rwa = (f"⏳ Your requisition {pr.get('number')} ({pr.get('branch')}) has waited {info['aging_days']:g} working days at {STAGE_LABEL.get(pr['status'])}.\n"
                   f"We have reminded {', '.join(r['name'].split()[0].title() for r in rows) or 'the approvers'}. Track it: {pr_link(pr['pr_id'])}")
            req_rows = await _dispatch(kind="aging_requester", pr=pr, people=[requester], wa_text=rwa, subject=f"[Nishka One] ⏳ {pr.get('number')} still waiting at {STAGE_LABEL.get(pr['status'])}",
                                       html=_html(f"{pr.get('number')} is still waiting", f"It has been {info['aging_days']:g} working days at {STAGE_LABEL.get(pr['status'])}. The approver(s) have been reminded.", _pr_rows(pr), "Track requisition", pr_link(pr["pr_id"]), "#B45309"),
                                       settings=settings, notif_title=f"⏳ {pr.get('number')} still waiting", notif_type="proc_aging_requester")
        alert = {"stage": pr["status"], "since": info["stage_since"], "at": _iso(now), "days": info["aging_days"], "by": requested_by or "scheduler",
                 "recipients": [r["employee_id"] for r in rows]}
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"aging_alert": alert}, "$push": {"history": {
            "at": _iso(now), "by": SYSTEM, "action": "aging_alert", "note": f"{info['aging_days']:g} working days at {STAGE_LABEL.get(pr['status'])} — nudged {', '.join(r['name'] for r in rows) or 'nobody (no approvers found)'}"}}})
        await db[AGING_LOG].insert_one({"log_id": str(uuid.uuid4()), **base, "at": _iso(now), "by": requested_by or "scheduler", "approvers": rows, "requester": req_rows})
        results.append({**base, "nudged": rows, "requester": req_rows})
    out = {"checked": checked, "aging": len(results), "nudged": sum(1 for r in results if r.get("nudged") is not None), "dry_run": dry_run,
           "limit_working_days": limit, "results": results, "ran_at": _iso(now)}
    if not dry_run:
        await db.proc_settings.update_one({"key": "main"}, {"$set": {"aging_last_run": {"at": _iso(now), "checked": checked, "aging": out["aging"], "nudged": out["nudged"], "by": requested_by or "scheduler"}}}, upsert=True)
    return out


async def _loop():
    logger.info("[proc-aging] hourly requisition aging scheduler started")
    await asyncio.sleep(120)
    while True:
        try:
            if (_now() + UAE).hour in AGING_HOURS_UAE:
                res = await run_aging_check()
                if res.get("nudged"):
                    logger.info("[proc-aging] nudged %s requisition(s)", res["nudged"])
        except Exception as e:  # noqa: BLE001
            logger.error("[proc-aging] loop error: %s", e)
        await asyncio.sleep(3600)


def start_procurement_aging_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())


# ─────────────────────────────── endpoints ───────────────────────────────
class RunIn(BaseModel):
    dry_run: Optional[bool] = False


async def _gate(request: Request) -> tuple:
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not (caps["admin"] or caps["procurement"] or caps["finance"]):
        raise HTTPException(status_code=403, detail="Only procurement, finance or admin can run the aging check")
    return actor, settings, caps


@router.get("/status")
async def aging_status(request: Request):
    """Currently aging requisitions (over the working-day limit) + last scheduler run."""
    actor, settings, caps = await _gate(request)
    now = _now()
    rows = []
    async for pr in db.proc_requisitions.find({"status": {"$in": list(STAGES)}}, {"_id": 0, "history": 0}):
        info = aging_info(pr, settings, now)
        rows.append({"pr_id": pr["pr_id"], "number": pr.get("number"), "branch": pr.get("branch"), "status": pr["status"], "stage_label": STAGE_LABEL.get(pr["status"]),
                     "est_total": pr.get("est_total"), "requested_by": pr.get("requested_by"), **info})
    rows.sort(key=lambda r: -r["aging_days"])
    return {"limit_working_days": float(settings.get("aging_working_days") or 2), "enabled": bool(settings.get("aging_enabled", True)),
            "aging": [r for r in rows if r["is_aging"]], "pending": rows, "last_run": settings.get("aging_last_run"),
            "schedule": "hourly, 08:00–20:00 UAE, Mon–Sat working days"}


@router.post("/run-now")
async def aging_run_now(body: RunIn, request: Request):
    actor, settings, caps = await _gate(request)
    return await run_aging_check(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@router.get("/log")
async def aging_log(request: Request, limit: int = 100):
    await _gate(request)
    rows = await db[AGING_LOG].find({}, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 500)))
    return {"log": rows}
