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
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers import proc_fx as fx  # pt.544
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
STAGES = ("pending_line_manager", "pending_store_head", "pending_cluster_head", "pending_tech_validation", "pending_category_head", "pending_budget", "pending_operations", "pending_finance", "pending_md", "pending_chairman", "pending_issue")
STAGE_LABEL = {"pending_line_manager": "Line Manager / HOD approval", "pending_store_head": "Store Head approval", "pending_cluster_head": "Cluster Head approval", "pending_category_head": "Category Head approval", "pending_tech_validation": "Technical validation", "pending_md": "Managing Director approval", "pending_chairman": "Chairman approval (over department budget)", "pending_budget": "Budget Controller approval",
               "pending_operations": "Operations Head approval", "pending_finance": "Finance approval", "pending_issue": "HO store issue",
               "pending_procurement": "Procurement review", "pending_coo": "COO approval"}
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


def _money(v, cur=None) -> str:
    return fx.money(v, cur or "AED")   # pt.544 — USD / INR purchase orders and payments


def _base_url() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def app_url() -> str:
    """pt.438 — the app's own web site (Expo web on Render). App screens (/procurement/<id>, /tickets/…, /it-assets) link HERE,
    never to the api domain, which no longer carries a copy of the app. Preview serves the app at the backend URL itself."""
    return (os.environ.get("APP_PUBLIC_URL") or ("https://nishkaone.nishkajewellery.com" if os.environ.get("RENDER") else _base_url())).rstrip("/")


def pr_link(pr_id: str, act: str = "") -> str:
    """pt.499 — one link for every alert: /api/procurement/open/<id> sends a phone to the app screen (`act` pre-opens the
    Approve / Return / Reject dialog there) and a computer to the portal's Procurement section (user decision 11/11/2026)."""
    return f"{_base_url()}/api/procurement/open/{pr_id}" + (f"?act={act}" if act else "")


def inbox_link() -> str:
    return f"{_base_url()}/api/procurement/open/inbox"


def quote_scan_link(scan_id: str) -> str:
    return f"{_base_url()}/api/procurement/open/quote-scan?scan_id={scan_id}"


_MOBILE_UA = ("mobi", "android", "iphone", "ipad", "ipod", "windows phone")


def open_target(target: str, user_agent: str, act: str = "", scan_id: str = "") -> str:
    """Where /api/procurement/open/<target> lands: phone → app, computer → portal (embedded Procurement)."""
    import re
    from urllib.parse import quote
    target = target if re.fullmatch(r"[A-Za-z0-9-]{1,64}", target or "") else "inbox"
    act = act if act in ("approve", "return", "reject") else ""
    scan_id = scan_id if re.fullmatch(r"[A-Za-z0-9-]{1,64}", scan_id or "") else ""
    phone = any(k in (user_agent or "").lower() for k in _MOBILE_UA)
    if phone:
        if target == "inbox":
            return f"{app_url()}/procurement?tab=approvals"
        if target == "quote-scan":
            return f"{app_url()}/procurement/quote-scan" + (f"?scan_id={scan_id}" if scan_id else "")
        return f"{app_url()}/procurement/{target}" + (f"?act={act}" if act else "")
    route = {"inbox": "/approvals", "quote-scan": "/quote-scan" + (f"?scan_id={scan_id}" if scan_id else "")}.get(target, f"/requisitions/{target}")
    return f"{_base_url()}/api/portal?page=procurement&route={quote(route, safe='/')}"


def _first(name: str) -> str:
    return (str(name or "").split() or ["there"])[0].title()


def _lines_brief(pr: dict, n: int = 3) -> str:
    ls = pr.get("lines") or []
    out = "; ".join(f"{l.get('description')} × {float(l.get('qty') or 0):g}{(' ' + l['unit']) if l.get('unit') else ''}" for l in ls[:n])
    out += f" (+{len(ls) - n} more)" if len(ls) > n else ""
    fe = pr.get("for_employee") or {}
    return out + (f" — for {fe['name']}" if fe.get("name") else "")  # pt.333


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
    """{stage_since, aging_days (working days, 1 dp), is_aging, aging_alerted, nudge_count, last_nudge_at, next_nudge_at}.
    pt.328 — reminders REPEAT every `aging_working_days` working days while the PR stays at the same stage;
    `aging_alerted` is True only while the next repeat is not yet due."""
    if pr.get("status") not in STAGES:
        return {"stage_since": None, "aging_days": 0.0, "is_aging": False, "aging_alerted": False, "nudge_count": 0, "last_nudge_at": None, "next_nudge_at": None}
    since_iso = stage_since(pr)
    since = _parse(since_iso)
    if not since:
        return {"stage_since": since_iso, "aging_days": 0.0, "is_aging": False, "aging_alerted": False, "nudge_count": 0, "last_nudge_at": None, "next_nudge_at": None}
    now = now or _now()
    days = working_seconds(since, now) / 86400.0
    limit = float(settings.get("aging_working_days") or 2)
    alert = pr.get("aging_alert") or {}
    same_stage = alert.get("stage") == pr.get("status") and alert.get("since") == since_iso
    count = int(alert.get("count") or (1 if same_stage else 0)) if same_stage else 0
    last = _parse(alert.get("at")) if same_stage else None
    repeat_due = bool(last and working_seconds(last, now) / 86400.0 >= limit)
    return {"stage_since": since_iso, "aging_days": round(days, 1), "is_aging": days > limit,
            "aging_alerted": same_stage and not repeat_due, "nudge_count": count, "last_nudge_at": alert.get("at") if same_stage else None,
            "next_nudge_at": _iso(_next_working_instant(last, limit)) if last and not repeat_due else None}


def _next_working_instant(start: datetime, working_days: float) -> datetime:
    """start + N working days (Mon–Sat), skipping Sundays."""
    cur, left = start.astimezone(timezone.utc) + UAE, working_days * 86400.0
    while left > 0:
        nxt = (cur + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        if cur.weekday() == 6:
            cur = nxt
            continue
        seg = (nxt - cur).total_seconds()
        if seg >= left:
            cur = cur + timedelta(seconds=left)
            left = 0
        else:
            left -= seg
            cur = nxt
    return cur - UAE


async def approver_managers(approvers: list) -> list:
    """pt.328 — each approver's own Line Manager / HOD / Director (first active one on the record), excluding the approvers themselves."""
    ids = {str(p.get("employee_id")) for p in approvers}
    out = []
    for p in approvers:
        u = await db.users.find_one({"employee_id": str(p.get("employee_id"))}, {"_id": 0, "manager_id": 1, "hod_id": 1, "director_id": 1})
        for key in ("manager_id", "hod_id", "director_id"):
            mid = str((u or {}).get(key) or "").strip()
            if mid and mid not in ids and await db.users.find_one({"employee_id": mid, **_ACTIVE}, {"_id": 1}):
                out.append(mid)
                ids.add(mid)
                break
    return await _contacts({"employee_id": {"$in": out}}) if out else []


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


async def stage_approvers(stage: str, settings: dict, pr: Optional[dict] = None) -> list:
    """Who can act on a stage — mirrors procurement._caps/_can_act: Store Head comes from
    Branch Management (director → manager, never the requester); the other stages use the
    explicit Settings lists first, then department/HOD inference, then COOs as the fallback."""
    coos = {"role": {"$in": list(COO_ROLES)}}
    if stage == "pending_line_manager":  # pt.305 — the requester's own manager / HOD
        ids = [str(x) for x in ((pr or {}).get("line_manager_ids") or []) if str(x)]
        return await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if stage == "pending_store_head":
        ids = store_head_ids(pr or {}, await branch_heads())
        return await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if stage == "pending_cluster_head":  # the Store Head's own manager
        ids = [str(x) for x in ((pr or {}).get("cluster_head_ids") or []) if str(x)]
        return await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if stage == "pending_category_head":
        ids = [str(x) for x in ((pr or {}).get("category_owner_ids") or []) if str(x)]
        return await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if stage == "pending_tech_validation":  # pt.313 — the category's technical validator(s)
        ids = [str(x) for x in ((pr or {}).get("tech_validator_ids") or []) if str(x)]
        return await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if stage == "pending_md":  # pt.313 — Managing Director above the threshold
        ids = [str(x) for x in (settings.get("md_ids") or []) if str(x)]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        return people or await _contacts({"role": "md"}) or await _contacts(coos)
    if stage == "pending_chairman":   # over the department budget
        return await _contacts({"role": "chairman"})
    if stage == "pending_issue":
        # pt.284 — named HO store-keepers (Settings issue_ids) + the request's issuer_ids (category / dept heads) get the alert;
        # procurement team + HR are the fallback only when nobody is named
        ids = [str(x) for x in {*((pr or {}).get("issuer_ids") or []), *(settings.get("issue_ids") or [])} if str(x)]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        if not people:
            people = await procurement_team(settings) + await _contacts({"role": "hr"})
        return list({p["employee_id"]: p for p in people}.values())
    if stage == "pending_budget":
        # pt.499 — department-wise: the requester's department head, fixed on the request at submit (budget_approver_ids)
        own = [str(x) for x in ((pr or {}).get("budget_approver_ids") or []) if str(x)]
        if own:
            return await _contacts({"employee_id": {"$in": own}})
        ids = [str(x) for x in (settings.get("budget_ids") or []) if str(x)]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        if not people:
            people = await _contacts({"$or": [{"designation": {"$regex": "BUDGET", "$options": "i"}}, {"department": {"$regex": "BUDGET", "$options": "i"}}]})
        if not people:   # pt.514 — never every COO / director at once: the Operations approver(s) first
            ops = [str(x) for x in (settings.get("operations_ids") or []) if str(x)]
            people = await _contacts({"employee_id": {"$in": ops}}) if ops else []
        return people or await _contacts(coos)
    if stage == "pending_operations":
        ids = [str(x) for x in (settings.get("operations_ids") or []) if str(x)]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        return people or await _contacts({"role": "coo"}) or await _contacts(coos)
    if stage == "pending_finance":
        ids = [str(x) for x in (settings.get("finance_ids") or []) if str(x)]
        people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
        if not people:
            people = await _contacts({"role": "hod", "department": {"$regex": "FINANCE|ACCOUNT", "$options": "i"}})
        if not people:
            head = await get_department_head("FINANCE & ACCOUNTS")
            people = await _contacts({"employee_id": str(head)}) if head else []
        return people or await _contacts(coos)
    return []


async def requester_dept_head(pr: dict, settings: dict) -> Optional[str]:
    """pt.499 — the requester's department head: Head Office → the HOD on the Departments master for the request's department;
    a store → the store's Director (Branch Management). Never the requester — then whoever the requester reports to."""
    requester = str((pr.get("requested_by") or {}).get("employee_id") or "")
    branch = str(pr.get("branch") or "").upper()
    if branch == str(settings.get("ho_branch") or "HO").upper():
        head = await get_department_head(pr.get("department") or "", auto_infer=False)
    else:
        h = (await branch_heads()).get(branch) or {}
        head = h.get("director_id") or h.get("manager_id")
    u = await db.users.find_one({"employee_id": requester}, {"_id": 0, "director_id": 1, "manager_id": 1}) or {}
    for cand in (head, u.get("director_id"), u.get("manager_id")):
        c = str(cand or "").strip()
        if c and c != requester and await db.users.find_one({"employee_id": c, **_ACTIVE}, {"_id": 1}):
            return c
    return None


async def po_escalation_people(pr: dict, settings: dict) -> list:
    """pt.499 — who a 'PO still pending' reminder is copied to after PO_ESCALATE_AFTER_WD: the request's Category Head(s), the
    requester's department head and the named escalation contacts (Settings aging_cc_ids, default Javeed) — department-wise,
    so e.g. Vibin only hears about the categories he heads (gold / diamond stock, packaging)."""
    ids = [str(x) for x in (pr.get("category_owner_ids") or []) if str(x)]
    head = await requester_dept_head(pr, settings)
    ids += [head] if head else []
    ids += [str(x) for x in (settings.get("aging_cc_ids") or ["007"]) if str(x)]
    return await _contacts({"employee_id": {"$in": list(dict.fromkeys(ids))}}) if ids else []


async def procurement_team(settings: dict) -> list:
    """Procurement people (Settings list → PROCUREMENT/PURCHASE department → COOs) — they raise the PO."""
    ids = [str(x) for x in (settings.get("procurement_ids") or []) if str(x)]
    people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if not people:
        people = await _contacts({"department": {"$regex": "PROCUREMENT|PURCHAS", "$options": "i"}})
    return people or await _contacts({"role": {"$in": list(COO_ROLES)}})


async def po_issuer_ids_for(category_id: Optional[str]) -> list:
    """pt.320 — the people named on the category as 'raises the PO' (empty when the category defers to the Procurement team)."""
    if not category_id:
        return []
    cat = await db.proc_categories.find_one({"category_id": category_id}, {"_id": 0, "po_issuer_ids": 1}) or {}
    return [str(x) for x in (cat.get("po_issuer_ids") or []) if str(x)]


async def po_team(pr: Optional[dict], settings: dict) -> list:
    """Who raises / follows the PO for THIS request: the category's named PO owners (e.g. the IT head for IT & Electronics,
    the gold / diamond buyers for stock) — else the Procurement team from Settings."""
    ids = await po_issuer_ids_for((pr or {}).get("category_id"))
    people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
    return people or await procurement_team(settings)


async def branch_heads() -> dict:
    """{BRANCH: {director_id, manager_id}} for active branches (Branch Management is the source of truth)."""
    out = {}
    async for b in db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1, "name": 1, "director_id": 1, "manager_id": 1}):
        for key in (b.get("branch_id"), b.get("name")):
            if key:
                out[str(key).upper()] = {"director_id": str(b.get("director_id") or "").strip() or None, "manager_id": str(b.get("manager_id") or "").strip() or None}
    return out


def store_head_ids(pr: dict, heads: dict) -> list:
    """Store Head approver for a PR: the branch Director; the Manager only when no Director is configured.
    pt.332 — when the Director raises the request himself the step is SKIPPED (never routed down to his own manager)."""
    h = heads.get(str(pr.get("branch") or "").upper()) or {}
    requester = str((pr.get("requested_by") or {}).get("employee_id") or "")
    director, manager = h.get("director_id"), h.get("manager_id")
    if director:
        return [] if director == requester else [director]
    if manager and manager != requester:
        return [manager]
    return []


def store_head_self_raised(pr: dict, heads: dict) -> bool:
    """True when the branch's Store Head (Director, or the Manager where no Director exists) is the requester."""
    h = heads.get(str(pr.get("branch") or "").upper()) or {}
    requester = str((pr.get("requested_by") or {}).get("employee_id") or "")
    head = h.get("director_id") or h.get("manager_id")
    return bool(head) and head == requester


async def above_store_head(pr: dict) -> list:
    """pt.332 — who sits above a Store Head who raised his own request: his director / manager / HOD on the HR record,
    else the zonal / cluster director(s) covering the branch. People already in the chain are left out."""
    requester = str((pr.get("requested_by") or {}).get("employee_id") or "")
    u = await db.users.find_one({"employee_id": requester}, {"_id": 0, "director_id": 1, "manager_id": 1, "hod_id": 1}) or {}
    ids = [str(u.get(k)) for k in ("director_id", "manager_id", "hod_id") if u.get(k) and str(u.get(k)) != requester]
    people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if not people:
        people = await _contacts({"role": {"$in": ["zonal_director", "cluster_director"]}, "assigned_branches": str(pr.get("branch") or "").upper()})
    in_chain = {str(x) for k in ("category_owner_ids", "line_manager_ids", "tech_validator_ids") for x in (pr.get(k) or [])}
    return [p for p in people if p["employee_id"] not in in_chain and p["employee_id"] != requester]


async def notify_store_head_fyi(pr: dict, actor: Optional[dict], settings: dict) -> list:
    """pt.332 — FYI to the person above the Store Head when the Store Head raised the request himself (step skipped)."""
    people = await above_store_head(pr)
    if not people:
        return []
    rb, num, link = pr.get("requested_by") or {}, pr.get("number"), pr_link(pr["pr_id"])
    nxt = STAGE_LABEL.get(pr.get("status"), pr.get("status"))
    head = f"ℹ️ FYI · {num} raised by the Store Head"
    lead = f"{rb.get('name')} (Store Head, {pr.get('branch')}) raised this request himself, so the Store Head step was skipped — it went straight to {nxt}. No action needed; open it if you want to step in."
    wa = f"{head} · {pr.get('branch')} · {fx.pr_money(pr)} | {lead} | Items: {_lines_brief(pr)} | Open: {link}"
    return await _dispatch(kind="store_head_fyi", pr=pr, people=people, wa_text=wa, subject=f"[Nishka One] {head}", html=_html(head, lead, _pr_rows(pr), "Open requisition", link, "#0F6E9E"),
                           settings=settings, notif_title=head[:80], notif_type="proc_store_head_fyi", exclude_id=str((actor or {}).get("employee_id") or "") or None, stage=pr.get("status") or "")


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
      <p style="margin:14px 0 0;font-size:11px;color:#9CA3AF">Opens the request in the Nishka One app — sign in if prompted. Automated notification, please do not reply.</p>
    </div></div></body></html>"""


def _pr_rows(pr: dict) -> list:
    rb = pr.get("requested_by") or {}
    rows = [("Requisition", pr.get("number", "")), ("Type", pr.get("type_label") or {"issue": "Issue from HO store", "bill": "Bill / expense approval"}.get(pr.get("request_type") or "", "Purchase")),
            ("Category", pr.get("category_name") or "—"), ("Store", pr.get("branch", ""))]
    if pr.get("budget_category_name"):   # pt.630 — moved to another budget by an approver / Procurement
        rows.append(("Paid from", f"{pr['budget_category_name']} budget"))
    if pr.get("for_department"):
        rows.append(("For department", pr["for_department"]))
    if (pr.get("for_employee") or {}).get("name"):
        fe = pr["for_employee"]
        rows.append(("For", f"{fe['name']} ({fe.get('employee_id')})" + (f" · {fe['designation']}" if fe.get("designation") else "")))
    if pr.get("bill"):
        b = pr["bill"]
        rows += [("Bill", f"{b.get('bill_no', '')} · {b.get('supplier_name', '')}"), ("Bill amount", _money(b.get("amount_incl_vat"), pr.get("currency")))]
    rows += [("Estimated total", fx.pr_money(pr)),
             ("Priority", str(pr.get("priority") or "normal").title()), ("Needed by", _ddmmyyyy(pr.get("needed_by")) if pr.get("needed_by") else "—"),
             ("Requested by", f"{rb.get('name', '')} ({rb.get('employee_id', '')})"), ("Items", _lines_brief(pr, 5) or "—")]
    if pr.get("attachments"):
        rows.append(("Attachments", f"{len(pr['attachments'])} file(s)"))
    if (pr.get("budget") or {}).get("over"):
        rows.append(("⚠ Budget", pr["budget"]["headline"]))
    return rows


def _type_tag(pr: dict) -> str:
    return {"issue": "📤 Issue from HO", "bill": "🧾 Bill approval"}.get(pr.get("request_type") or "", "🛒 Purchase")


def approver_messages(pr: dict, stage: str, actor: Optional[dict], reason: str) -> tuple:
    rb = pr.get("requested_by") or {}
    label = f"{pr['category_head_label']} approval" if stage == "pending_category_head" and pr.get("category_head_label") else STAGE_LABEL.get(stage, stage)
    via = f"Forwarded by {actor.get('name')}" if reason == "forwarded" and actor else ("Re-submitted after changes" if reason == "resubmitted" else f"Submitted by {rb.get('name')}")
    if reason == "reminder":   # pt.572 — "Resend approval link"
        via = f"Submitted by {rb.get('name')} · fresh link sent by {(actor or {}).get('name') or 'the team'}"
    # single line — WhatsApp template variables must not contain newlines (see whatsapp_engati._sanitize_template_text)
    wa = (f"{_type_tag(pr)} · Approval needed · {pr.get('number')} · {pr.get('branch')} | {fx.pr_money(pr)} · {str(pr.get('priority') or 'normal').title()} priority"
          + (f" · {pr['category_name']}" if pr.get("category_name") else "")
          + (f" · needed by {_ddmmyyyy(pr['needed_by'])}" if pr.get("needed_by") else "")
          + (f" | ⚠ OVER BUDGET — {pr['budget']['headline']}" if (pr.get("budget") or {}).get("over") else "")
          + f" | Items: {_lines_brief(pr)} | {via}. Waiting for your {label}.")   # pt.547 — one_tap() adds the link (management) or the portal line
    subject = f"[Nishka One] Approval needed · {pr.get('number')} · {pr.get('branch')} · {fx.pr_money(pr)}"
    html = _html(f"{pr.get('number')} needs your {label}", f"{via}. Please approve through this e-mail or open the portal — you can also return it for changes or reject it.", _pr_rows(pr), "Review & approve", pr_link(pr["pr_id"], "approve"))
    return wa, subject, html


async def one_tap(pr: dict, stage: str, p: dict, wa: str, html: str, app_link: str) -> tuple:
    """pt.425 / pt.502 — the approver's own one-tap decide page (no sign-in, single use). pt.547 — on WhatsApp only the management
    list gets it, as ONE short link (the page shows the details + Approve / Return / Reject); everyone else gets the alert text only.
    E-mail always gets Approve / Reject buttons (both open the confirm page — nothing happens on a click alone)."""
    from routes.procurement_quick_decide import make_decide_link
    from routes.wa_links import one_tap_on_whatsapp, PORTAL_TAIL
    eid = str(p.get("employee_id"))
    wa = wa.replace(f" | Open: {app_link}", "").replace(app_link, "").rstrip(" |")
    wl = await make_decide_link(pr, stage, eid, "whatsapp") if await one_tap_on_whatsapp(eid) else None
    wa += f" | Approve or reject: {wl}" if wl else f" | {PORTAL_TAIL}"
    link = await make_decide_link(pr, stage, eid, "email")
    if not link:
        return wa, html
    btn = "display:inline-block;padding:11px 22px;border-radius:999px;color:#fff;font-weight:800;text-decoration:none;font-size:14px;margin:0 8px 8px 0"
    buttons = (f"<div style='margin:16px 0 4px'><a href='{link}?a=approve' style='{btn};background:#0F766E' data-testid='mail-one-tap-approve'>✓ Approve</a>"
               f"<a href='{link}?a=reject' style='{btn};background:#B91C1C' data-testid='mail-one-tap-reject'>✕ Reject</a></div>"
               "<p style='margin:0;font-size:12px;color:#6B7280'>No sign-in needed — Approve opens a one-tap confirm, Reject asks for a short reason. Valid 48 hours, for you only.</p>")
    return wa, html.replace("</div></div></body>", buttons + "</div></div></body>", 1)


def _step_of(pr: dict) -> str:
    """'step 3 of 6' for the current stage of a submitted request."""
    stages = [s for s in (pr.get("stages") or []) if s not in (pr.get("skipped_stages") or [])]
    return f"step {stages.index(pr['status']) + 1} of {len(stages)}" if pr.get("status") in stages else ""


def requester_messages(pr: dict, event: str, actor: Optional[dict], note: str, waiting: str = "") -> tuple:
    who = (actor or {}).get("name") or "the approver"
    num, link = pr.get("number"), pr_link(pr["pr_id"])
    nxt = STAGE_LABEL.get(pr.get("status"), "")
    q = f' — "{note.strip()}"' if (note or "").strip() else ""
    tk = pr.get("ticket_number")
    item = str(((pr.get("lines") or [{}])[0]).get("description") or "item").split("—")[0].strip().lower()
    if tk and event == "approved_stage":  # pt.336 — request tracker wording for ticket-born (device) requests
        step = _step_of(pr)
        head, lead, tone = f"✅ Your {item} request {tk} — approved by {who}", f"{step.capitalize() + ': ' if step else ''}now with {waiting or nxt} ({nxt}).{q}", "#0F6E9E"
    elif tk and event == "approved_final":
        head, lead, tone = f"🎉 Your {item} request {tk} is fully approved", f"{num} cleared every approval. Procurement will raise the purchase order next — you will be told when it arrives.", "#16A34A"
    elif event == "approved_stage":
        head, lead, tone = f"✅ {num} approved by {who}", f"Now waiting for {nxt}.", "#0F6E9E"
    elif event == "approved_final":
        head, lead, tone = f"🎉 {num} fully approved", "Procurement will now raise the purchase order.", "#16A34A"
    elif event == "rejected":
        head, lead, tone = f"❌ {num} rejected by {who}", f"Reason{q or ': not given'}.", "#DC2626"
    elif event == "returned":
        head, lead, tone = f"↩️ {num} returned for changes by {who}", f"Requested change{q or ''}. Edit the draft and re-submit.", "#B45309"
    elif event == "po_issued":
        head, lead, tone = f"📦 Purchase order {pr.get('po_number') or ''} issued for {num}", f"Supplier: {note or '—'}. Goods will be received against this PO at {pr.get('branch')}.", "#16A34A"
    elif event == "bill_approved":
        b = pr.get("bill") or {}
        head, lead, tone = f"🧾 Bill {b.get('bill_no') or ''} approved · {num}", f"Finance approved the {b.get('supplier_name') or ''} bill ({_money(b.get('amount_incl_vat'), pr.get('currency')) if b.get('amount_incl_vat') else _money(pr.get('est_total'))}). It is now in Invoices as {pr.get('inv_number') or 'an approved invoice'}, ready for payment.", "#16A34A"
    elif event == "issued":
        head, lead, tone = f"📤 {num} issued by {who}", f"The HO store has issued your request for {pr.get('branch')}{q}. Collect / receive the items at the store.", "#16A34A"
    elif event == "goods_received":
        head, lead, tone = f"📦 {num} — {'service received' if pr.get('supply_kind') == 'service' else 'goods received'}", f"Receipt confirmed by {who}{q}. Accounts will clear the supplier bill next.", "#16A34A"   # pt.590
    elif event == "bill_cleared":
        head, lead, tone = f"✅ {num} closed — bill cleared by Accounts", f"Payment {note or ''} recorded by {who}. Everything for this request is complete.", "#16A34A"
    else:
        head, lead, tone = f"{num} updated", event.replace("_", " "), "#C04365"
    wa = f"{head} · {pr.get('branch')} · {fx.pr_money(pr)} | {lead} | Open: {link}"
    subject = f"[Nishka One] {head}"
    return wa, subject, _html(head, lead, _pr_rows(pr), "Open requisition", link, tone)


def aging_messages(pr: dict, info: dict, limit: float, n: int = 1, cc_names: Optional[list] = None) -> tuple:
    label = STAGE_LABEL.get(pr.get("status"), pr.get("status"))
    days = info["aging_days"]
    nth = f"Reminder #{n} · " if n > 1 else ""
    cc = f" | Copied to {', '.join(cc_names)}" if cc_names else ""
    wa = (f"⏳ {nth}Requisition waiting {days:g} working days · {pr.get('number')} · {pr.get('branch')} | {fx.pr_money(pr)} · sitting at {label} since {_ddmmyyyy(info['stage_since'])} (limit {limit:g} working days)"
          f" | Items: {_lines_brief(pr)}{cc} | Please decide: {pr_link(pr['pr_id'])}")
    subject = f"[Nishka One] ⏳ {nth}{pr.get('number')} waiting {days:g} working days at {label}"
    html = _html(f"{pr.get('number')} has been waiting {days:g} working days" + (f" — reminder #{n}" if n > 1 else ""),
                 f"It has sat at <b>{label}</b> since {_ddmmyyyy(info['stage_since'])} — over the {limit:g}-working-day limit. Please approve, return or reject it." + (f" This reminder is copied to <b>{', '.join(cc_names)}</b>." if cc_names else ""),
                 _pr_rows(pr) + [("Stage", label), ("Waiting", f"{days:g} working days (Mon–Sat)"), ("Reminder", f"#{n} — repeats every {limit:g} working days")], "Decide now", pr_link(pr["pr_id"]), "#B45309")
    return wa, subject, html


# ─────────────────────────────── dispatch ───────────────────────────────
async def _qa_only(people: list, pr: Optional[dict], po: Optional[dict]) -> list:
    """pt.569 — a request / PO raised by a QA test account only ever reaches QA test accounts (real approvers are never pinged by tests)."""
    owner = str(((po or {}).get("created_by") or {}).get("employee_id") or ((pr or {}).get("requested_by") or {}).get("employee_id") or "")
    if not owner or not people or not await db.users.find_one({"employee_id": owner, "is_test_account": True}, {"_id": 1}):
        return people
    ids = [str(p.get("employee_id") or "") for p in people]
    test = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_test_account": True}, {"_id": 0, "employee_id": 1})}
    return [p for p in people if str(p.get("employee_id") or "") in test]


async def _dispatch(*, kind: str, pr: dict, people: list, wa_text: str, subject: str, html: str, settings: dict,
                    notif_title: str, notif_type: str, exclude_id: Optional[str] = None, stage: str = "", po: Optional[dict] = None,
                    ref: Optional[tuple] = None, inapp_only: bool = False, notif_message: str = "", personalize=None, email: bool = True, whatsapp: bool = True,
                    email_to_ids: Optional[set] = None) -> list:
    """ref=(reference_type, reference_id) overrides the in-app link target (holds / digests aren't PR- or PO-bound).
    inapp_only (pt.336) — quiet hop: in-app note only, no WhatsApp / e-mail. notif_message overrides the in-app body (default = head).
    personalize(person) -> (wa_text, html) (pt.425) — per-recipient text, e.g. the approver's own one-tap decide link. email=False skips e-mail.
    email_to_ids (pt.602) — ONE e-mail: these people in To, everyone else in CC (so each sees who else was told); WhatsApp / bell stay per person."""
    from routes.whatsapp_service import send_whatsapp_text
    from routes.email_service import send_email
    use_wa = settings.get("notify_whatsapp", True) and not inapp_only and whatsapp
    use_em = settings.get("notify_email", True) and not inapp_only and email
    people = await _qa_only(people, pr, po)
    rows, seen = [], set()
    wa_done, em_done = {}, {}   # pt.603 — one message per mobile number / e-mail address, even when several staff records share it
    for p in people:
        eid = p.get("employee_id")
        if not eid or eid in seen or eid == exclude_id:
            continue
        seen.add(eid)
        row = {"employee_id": eid, "name": p.get("name"), "whatsapp": None, "email": None}
        p_wa, p_html = wa_text, html
        if personalize:
            try:
                p_wa, p_html = await personalize(p)
            except Exception as e:  # noqa: BLE001
                logger.warning("[proc-notify] personalize failed for %s: %s", eid, e)
        mob = re.sub(r"\D", "", p.get("mobile") or "")
        if use_wa and mob and mob in wa_done and not personalize:
            row["whatsapp"] = f"same mobile as {wa_done[mob]} — sent once"
        elif use_wa:
            if mob:
                wa_done[mob] = p.get("name") or eid
                try:
                    r = await send_whatsapp_text(p["mobile"], p_wa, context={"module": "routes.procurement_alerts", "kind": kind, "employee_id": eid, "pr_id": pr.get("pr_id"),
                                                                              "ticket_id": ref[1] if ref and ref[0] == "ticket" else pr.get("ticket_id")})
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            else:
                row["whatsapp"] = "no mobile"
        if use_em and email_to_ids is not None:
            row["email"] = ("to" if eid in email_to_ids else "cc") if p.get("email") else "no email"
        elif use_em:
            addr = (p.get("email") or "").lower()
            if addr and addr in em_done and not personalize:
                row["email"] = f"same e-mail as {em_done[addr]} — sent once"
            elif p.get("email"):
                em_done[addr] = p.get("name") or eid
                try:
                    r = await send_email([p["email"]], subject, p_html)
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            else:
                row["email"] = "no email"
        rows.append(row)
    if use_em and email_to_ids is not None:
        mails = {p["employee_id"]: p["email"] for p in people if p.get("employee_id") in {r["employee_id"] for r in rows} and p.get("email")}
        to = [mails[r["employee_id"]] for r in rows if r["email"] == "to"]
        cc = [mails[r["employee_id"]] for r in rows if r["email"] == "cc"]
        if not to and cc:
            to, cc = cc[:1], cc[1:]
        if to:
            try:
                r = await send_email(list(dict.fromkeys(to)), subject, html, cc=[c for c in dict.fromkeys(cc) if c not in to] or None)
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            res = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            for row in rows:
                if row["email"] in ("to", "cc"):
                    row["email"] = f"{res} ({row['email']})"
    if rows:
        try:
            _rt, _rid = ref if ref else (("purchase_order", po["po_id"]) if po else ("requisition", pr.get("pr_id")))
            await create_bulk_notifications([r["employee_id"] for r in rows], notif_title, notif_message or wa_text.split(" | ")[0], notif_type,
                                            reference_type=_rt, reference_id=_rid)
        except Exception as e:  # noqa: BLE001
            logger.warning("[proc-notify] in-app notification failed: %s", e)
    await db[NOTIFY_LOG].insert_one({"log_id": str(uuid.uuid4()), "pr_id": pr.get("pr_id"), "number": pr.get("number"), "branch": pr.get("branch"), "kind": kind,
                                     "stage": stage or pr.get("status"), "at": _iso(_now()), "recipients": rows, "message": wa_text, "subject": subject,
                                     **({"po_id": po["po_id"], "po_number": po.get("number")} if po else {})})
    return rows


async def notify_stage(pr: dict, stage: str, actor: Optional[dict], settings: dict, reason: str = "submitted") -> list:
    people = await stage_approvers(stage, settings, pr)
    wa, subject, html = approver_messages(pr, stage, actor, reason)

    async def _personal(p: dict) -> tuple:
        return await one_tap(pr, stage, p, wa, html, pr_link(pr["pr_id"], "approve"))
    return await _dispatch(kind="approval_needed", pr=pr, people=people, wa_text=wa, subject=subject, html=html, settings=settings,
                           notif_title=f"Approval needed · {pr.get('number')}", notif_type="proc_approval_needed",
                           exclude_id=str((actor or {}).get("employee_id") or "") or None, stage=stage, personalize=_personal)


QUIET_TICKET_EVENTS = ("approved_stage", "po_issued", "goods_received", "bill_cleared")  # pt.336 — in-app only on ticket-born requests


async def notify_requester(pr: dict, event: str, actor: Optional[dict], settings: dict, note: str = "") -> list:
    person = await requester_contact(pr)
    if not person:
        return []
    waiting = ""
    if pr.get("ticket_number") and event == "approved_stage" and pr.get("status") in STAGE_LABEL:
        waiting = ", ".join(p.get("name") or p["employee_id"] for p in await stage_approvers(pr["status"], settings, pr)) or ""
    wa, subject, html = requester_messages(pr, event, actor, note, waiting)
    quiet = bool(pr.get("ticket_number")) and event in QUIET_TICKET_EVENTS
    lead = wa.split(" | ")[1] if " | " in wa else wa  # pt.336 — the in-app note carries the step detail, not just the headline
    rows = await _dispatch(kind=f"requester_{event}", pr=pr, people=[person], wa_text=wa, subject=subject, html=html, settings=settings,
                           notif_title=wa.split(" | ")[0][:80], notif_type=f"proc_{event}",
                           exclude_id=str((actor or {}).get("employee_id") or "") or None, inapp_only=quiet, notif_message=lead)
    fe = str((pr.get("for_employee") or {}).get("employee_id") or "")  # pt.336 — the person it is FOR follows along in-app
    gave = [str((h.get("from") or {}).get("employee_id") or "") for h in pr.get("handovers") or []]   # pt.624 — so does whoever handed it over
    follow = [x for x in dict.fromkeys([fe, *gave]) if x and x != person.get("employee_id") and x != str((actor or {}).get("employee_id") or "")]
    if follow:
        try:
            await create_bulk_notifications(follow, wa.split(" | ")[0][:80], lead, f"proc_{event}", reference_type="requisition", reference_id=pr.get("pr_id"))
        except Exception as e:  # noqa: BLE001
            logger.warning("[proc-notify] beneficiary note failed: %s", e)
    return rows


async def notify_people(pr: dict, kind: str, people: list, actor: Optional[dict], settings: dict, note: str = "") -> list:
    """pt.313 — one-liner alerts for the post-approval steps (Accounts gets the invoice, procurement hears the bill is cleared…)."""
    if not people:
        return []
    num, link = pr.get("number"), pr_link(pr["pr_id"])
    who = (actor or {}).get("name") or "someone"
    q = f" — {note.strip()}" if (note or "").strip() else ""
    heads = {"goods_received_finance": (f"📦 {'Service received' if pr.get('supply_kind') == 'service' else 'Goods received'} · {num}", f"{who} confirmed receipt{q}. The supplier invoice can now be matched and cleared."),
             "invoice_for_accounts": (f"🧾 Invoice submitted · {num}", f"{who} submitted the supplier invoice{q}. Please do the three-way check (request · PO · delivery) and clear the bill."),
             "invoice_variance": (f"⚠ Invoice differs from PO · {num}", f"{who} submitted a supplier invoice that does not match the recorded PO{q}. Check the quantities / prices with the supplier before clearing the bill."),
             "bill_cleared_procurement": (f"✅ Bill cleared · {num}", f"Accounts ({who}) cleared the bill{q}. The request is closed."),
             "po_auto_created": (f"🧾 PO created · {num}", f"Your scanned quotation is fully approved — purchase order {note.strip()} is ready to issue to the supplier.")}
    head, lead = heads.get(kind, (f"{num} updated", kind.replace("_", " ") + q))
    tone = "#C1121F" if kind == "invoice_variance" else "#0F766E"
    wa = f"{head} · {pr.get('branch')} · {fx.pr_money(pr)} | {lead} | Open: {link}"
    return await _dispatch(kind=kind, pr=pr, people=people, wa_text=wa, subject=f"[Nishka One] {head}", html=_html(head, lead, _pr_rows(pr), "Open requisition", link, tone), settings=settings,
                           notif_title=head[:80], notif_type=f"proc_{kind}", exclude_id=str((actor or {}).get("employee_id") or "") or None)


async def notify_po_date(po: dict, actor: dict, settings: dict) -> list:
    """pt.546 — the PO's creator hears (WhatsApp + e-mail + bell) that the in-charge set / reset the PO date on the draft, so they can issue it.
    pt.548 — on an issued PO the issuer hears it too (they re-send the new PDF)."""
    me = str(actor.get("employee_id") or "")
    ids = {str((po.get(k) or {}).get("employee_id") or "") for k in ("created_by", "issued_by")} - {"", me}
    if not ids:
        return []
    people = await _contacts({"employee_id": {"$in": sorted(ids)}})
    if not people:
        return []
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "history": 0}) or {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch")}
    who = actor.get("name") or "Procurement"
    # pt.548 — an issued PO gets a new version: the supplier needs the new PDF
    ask = "Please issue the PO to the supplier." if po.get("status") in (None, "draft") else \
        f"The PO is already issued — please re-send the new PDF (version {po.get('version') or 1}) to the supplier."
    if po.get("po_date"):
        d = datetime.strptime(po["po_date"], "%Y-%m-%d").strftime("%d/%m/%Y")
        head = f"📅 PO dated {d} · {po.get('number')}"
        lead = f"{who} set the PO date of {po.get('number')} to {d}" + (f" ({po['po_date_reason'][:120]})" if po.get("po_date_reason") else "") + f". {ask}"
    else:
        head = f"📅 PO date reset · {po.get('number')}"
        lead = f"{who} set the PO date of {po.get('number')} back to the real date. {ask}"
    link = po_link(po["po_id"])
    return await _dispatch(kind="po_date_set", pr=pr, people=people, wa_text=f"{head} | {lead} | Open: {link}", subject=f"[Nishka One] {head}",
                           html=_html(head, lead, [("Supplier", (po.get("supplier") or {}).get("name") or ""), ("PO total", _money(po.get("total"), po.get("currency")))], "Open purchase order", link, "#0F766E"),
                           settings=settings, notif_title=head[:80], notif_type="proc_po_date_set", po=po)


async def notify_po_cancelled(po: dict, actor: dict, settings: dict, reason: str = "") -> dict:
    """pt.499 — a cancelled PO: every colleague told about this request since the PO was raised (PO created / issued / signature /
    ready-for-PO alerts), the requester and the PO's creator get 'cancelled — ignore the earlier message'; the supplier too when the
    PO had been sent to them (e-mail and / or WhatsApp). Recorded on the PO."""
    from routes.email_service import send_email
    from routes.whatsapp_service import send_whatsapp_text
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "history": 0}) or {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch")}
    ids = set()
    async for n in db[NOTIFY_LOG].find({"pr_id": po.get("pr_id"), "at": {"$gte": str(po.get("created_at") or "")}}, {"_id": 0, "recipients.employee_id": 1}):
        ids.update(str(r.get("employee_id")) for r in n.get("recipients") or [] if r.get("employee_id"))
    ids.update(str(x) for x in ((po.get("created_by") or {}).get("employee_id"), (pr.get("requested_by") or {}).get("employee_id")) if x)
    ids -= {"system", "supplier", str(actor.get("employee_id") or "")}
    people = await _contacts({"employee_id": {"$in": sorted(ids)}}) if ids else []
    who = actor.get("name") or "Procurement"
    head = f"❌ PO cancelled · {po.get('number')} · {pr.get('number') or ''}".rstrip(" ·")
    lead = (f"{who} cancelled purchase order {po.get('number')}" + (f" ({reason.strip()[:120]})" if (reason or "").strip() else "")
            + ". Please ignore the earlier message about it — nothing will be ordered on this PO.")
    staff = await _dispatch(kind="po_cancelled", pr=pr, people=people, wa_text=f"{head} | {lead} | Open: {pr_link(pr['pr_id'])}", subject=f"[Nishka One] {head}",
                            html=_html(head, lead, _pr_rows(pr), "Open requisition", pr_link(pr["pr_id"]), "#C1121F"), settings=settings,
                            notif_title=head[:80], notif_type="proc_po_cancelled", po=po) if people else []
    supplier = {}
    mails = po.get("supplier_emails") or []
    wa_sent = any(str(r.get("whatsapp") or "") == "sent" for r in po.get("supplier_ack_reminders") or [])
    if mails or wa_sent:
        from routes.procurement_po_docs import _supplier_phone
        co = settings.get("company_name") or "Nishka Jewellery LLC"
        text = f"{co}: Purchase Order {po.get('number')} ({_money(po.get('total'), po.get('currency'))}) has been cancelled — please do not supply against it and ignore our earlier message about this PO."
        to = str(mails[-1].get("to") or "").strip() if mails else ""
        if to:
            try:
                r = await send_email([to], f"Cancelled: Purchase Order {po.get('number')} — {co}", f"<p>Dear supplier,</p><p>{text}</p><p>Regards,<br>{co}</p>")
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            supplier["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
        phone = _supplier_phone(po) if wa_sent else ""
        if phone:
            try:
                r = await send_whatsapp_text(phone, text, context={"module": "routes.procurement_alerts", "kind": "po_cancelled_supplier", "po_id": po.get("po_id")})
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            supplier["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
    note = "Cancellation notice → " + (", ".join(s["name"] for s in staff) or "no colleagues") + (f" · supplier ({', '.join(f'{k} {v}' for k, v in supplier.items())})" if supplier else "")
    await db.proc_purchase_orders.update_one({"po_id": po.get("po_id")}, {"$set": {"cancel_notice": {"at": _iso(_now()), "staff": staff, "supplier": supplier}},
                                                                          "$push": {"history": {"at": _iso(_now()), "by": SYSTEM, "action": "cancel_notice", "note": note}}})
    return {"staff": staff, "supplier": supplier}


async def notify_ready_for_po(pr: dict, actor: Optional[dict], settings: dict) -> list:
    people = await po_team(pr, settings)
    wa = (f"🧾 Ready for purchase order · {pr.get('number')} · {pr.get('branch')} | {fx.pr_money(pr)} — fully approved"
          + (f" (supplier {pr['selected_supplier_name']})" if pr.get("selected_supplier_name") else "") + f" | Create the PO: {pr_link(pr['pr_id'])}")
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
    uae = now + UAE
    if not force and (uae.weekday() == 6 or not 9 <= uae.hour < 18):  # pt.508 — reminders 09:00–18:00 UAE, never on Sundays
        return {"skipped": True, "reason": "outside 09:00–18:00 UAE / Sunday", "limit_working_days": limit}
    checked, results = 0, []
    async for pr in db.proc_requisitions.find({"status": {"$in": list(STAGES)}}, {"_id": 0}):
        checked += 1
        info = aging_info(pr, settings, now)
        if not info["is_aging"]:
            continue
        base = {"pr_id": pr["pr_id"], "number": pr.get("number"), "branch": pr.get("branch"), "stage": pr["status"], "stage_label": STAGE_LABEL.get(pr["status"]),
                "aging_days": info["aging_days"], "stage_since": info["stage_since"], "est_total": pr.get("est_total")}
        if info["aging_alerted"]:
            results.append({**base, "skipped": f"reminder #{info['nudge_count']} sent {_ddmmyyyy(info['last_nudge_at'])} — next one {_ddmmyyyy(info['next_nudge_at']) if info.get('next_nudge_at') else 'soon'}", "nudge_count": info["nudge_count"]})
            continue
        n = int(info["nudge_count"]) + 1
        approvers = await stage_approvers(pr["status"], settings, pr)
        requester = await requester_contact(pr)
        # pt.328 — reminder #2 copies each approver's own manager / HOD; reminder #3+ also copies the named escalation contacts (default Javeed 007)
        cc = []
        if n >= 2:
            cc += await approver_managers(approvers)
        if n >= 3:
            cc_ids = [str(x) for x in (settings.get("aging_cc_ids") or ["007"]) if str(x)]
            have = {p["employee_id"] for p in approvers + cc}
            cc += [p for p in (await _contacts({"employee_id": {"$in": cc_ids}}) if cc_ids else []) if p["employee_id"] not in have]
        cc_names = [p["name"].split()[0].title() if p.get("name") else p["employee_id"] for p in cc]
        if dry_run:
            results.append({**base, "nudge_no": n, "would_notify": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile")), "has_email": bool(p.get("email"))} for p in approvers],
                            "would_cc": [{"employee_id": p["employee_id"], "name": p["name"]} for p in cc], "requester": requester and {"employee_id": requester["employee_id"], "name": requester["name"]}})
            continue
        wa, subject, html = aging_messages(pr, info, limit, n, cc_names)
        appr_ids = {p["employee_id"] for p in approvers}

        async def _aging_personal(p: dict, _pr=pr, _wa=wa, _html=html, _ids=appr_ids) -> tuple:  # pt.502 — approvers can decide straight from the reminder
            if p.get("employee_id") not in _ids:
                return _wa, _html
            return await one_tap(_pr, _pr["status"], p, _wa, _html, pr_link(_pr["pr_id"]))
        all_rows = await _dispatch(kind="aging_approver", pr=pr, people=approvers + cc, wa_text=wa, subject=subject, html=html, settings=settings,
                                   notif_title=f"⏳ {pr.get('number')} waiting {info['aging_days']:g} working days" + (f" · reminder #{n}" if n > 1 else ""), notif_type="proc_aging",
                                   personalize=_aging_personal, whatsapp=False)  # pt.508 — reminders by e-mail (+ bell) only
        rows, cc_rows = [r for r in all_rows if r["employee_id"] in appr_ids], [r for r in all_rows if r["employee_id"] not in appr_ids]
        req_rows = []   # pt.514 — requesters hear only approvals and 'PO created', never 'still waiting' reminders
        prev = pr.get("aging_alert") or {}
        alert = {"stage": pr["status"], "since": info["stage_since"], "at": _iso(now), "days": info["aging_days"], "by": requested_by or "scheduler",
                 "recipients": [r["employee_id"] for r in all_rows], "count": n, "first_at": (prev.get("first_at") or prev.get("at")) if info["nudge_count"] else _iso(now), "cc": [p["employee_id"] for p in cc]}
        note = f"Reminder #{n} · {info['aging_days']:g} working days at {STAGE_LABEL.get(pr['status'])} — nudged {', '.join(r['name'] for r in rows) or 'nobody (no approvers found)'}" + (f" · copied {', '.join(p['name'] for p in cc)}" if cc else "")
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"aging_alert": alert}, "$push": {"history": {"at": _iso(now), "by": SYSTEM, "action": "aging_alert", "note": note}}})
        await db[AGING_LOG].insert_one({"log_id": str(uuid.uuid4()), **base, "nudge_no": n, "at": _iso(now), "by": requested_by or "scheduler", "approvers": rows, "cc": cc_rows, "requester": req_rows})
        results.append({**base, "nudge_no": n, "nudged": rows, "cc": cc_rows, "requester": req_rows})
    out = {"checked": checked, "aging": len(results), "nudged": sum(1 for r in results if r.get("nudged") is not None), "dry_run": dry_run,
           "limit_working_days": limit, "results": results, "ran_at": _iso(now)}
    if not dry_run:
        await db.proc_settings.update_one({"key": "main"}, {"$set": {"aging_last_run": {"at": _iso(now), "checked": checked, "aging": out["aging"], "nudged": out["nudged"], "by": requested_by or "scheduler"}}}, upsert=True)
    return out


async def _loop():
    logger.info("[proc-aging] hourly requisition aging + delivery reminder scheduler started")
    await asyncio.sleep(120)
    while True:
        try:
            if (_now() + UAE).hour in AGING_HOURS_UAE:
                if os.environ.get("SAFETY_MODE", "false").strip().lower() not in ("true", "1", "yes"):   # pt.633 — live only: a preview copy never moves requests by itself
                    try:
                        from routes.procurement_budget import release_budget_waits
                        bres = await release_budget_waits()
                        if bres.get("moved"):
                            logger.info("[proc-budget] %s request(s) within AED %s left the Budget Controller step: %s", len(bres["moved"]), bres["limit"], [m["number"] for m in bres["moved"]])
                    except Exception as e:  # noqa: BLE001
                        logger.warning("[proc-budget] releasing the waiting requests failed: %s", e)
                    try:   # pt.645 — subscriptions: the month's bill raised by itself on the bill day, or the one-tap reminder
                        from routes.procurement_subscriptions import run_subscriptions
                        ures = await run_subscriptions()
                        if ures.get("raised") or ures.get("reminded"):
                            logger.info("[proc-subscriptions] %s bill(s) raised by themselves, %s reminder(s)", ures["raised"], ures["reminded"])
                    except Exception as e:  # noqa: BLE001
                        logger.warning("[proc-subscriptions] the daily check failed: %s", e)
                res = await run_aging_check()
                if res.get("nudged"):
                    logger.info("[proc-aging] nudged %s requisition(s)", res["nudged"])
                dres = await run_delivery_reminders()
                if dres.get("sent"):
                    logger.info("[proc-deliveries] sent %s delivery reminder(s)", dres["sent"])
                hres = await run_hold_expiry()
                if hres.get("expired"):
                    logger.info("[proc-holds] lifted %s lapsed hold(s)", hres["expired"])
                gres = await run_overstock_digest()
                if gres.get("sent"):
                    logger.info("[proc-digest] overstock digest sent to %s", gres["sent"])
                from routes.procurement_recurring import run_recurring_reminders  # pt.285 — monthly bill reminders on the 1st
                rres = await run_recurring_reminders()
                if rres.get("sent"):
                    logger.info("[proc-recurring] %s monthly bill reminder(s) sent", rres["sent"])
                from routes.assets import run_asset_digest, run_receipt_reminders  # pt.309 Monday digest · pt.311 receipt reminders
                ares = await run_asset_digest()
                if ares.get("sent"):
                    logger.info("[asset-digest] Monday IT digest sent to %s", ares["sent"])
                rres2 = await run_receipt_reminders()
                if rres2.get("nudged") or rres2.get("it_alerts"):
                    logger.info("[asset-reminders] nudged %s · IT alerts %s", rres2.get("nudged"), rres2.get("it_alerts"))
                pres = await run_po_owner_reminders()  # pt.322 — approved but no PO after 2 working days
                if pres.get("nudged"):
                    logger.info("[proc-po-nudge] nudged %s approved request(s) without a PO", pres["nudged"])
                cres = await run_po_copy_reminders()  # pt.378 — PO recorded yesterday without the PO copy
                if cres.get("nudged"):
                    logger.info("[proc-po-copy] reminded %s recorder(s) to attach the PO copy", cres["nudged"])
                from routes.procurement_po_docs import run_signature_reminders, run_supplier_ack_reminders  # pt.343 · pt.352
                sres = await run_signature_reminders()
                if sres.get("nudged"):
                    logger.info("[proc-signatures] reminded signers on %s draft PO(s)", sres["nudged"])
                kres = await run_supplier_ack_reminders()
                if kres.get("sent"):
                    logger.info("[proc-supplier-ack] re-sent the confirmation request on %s PO(s)", kres["sent"])
                from routes.travel_notify import run_travel_reminders  # pt.353 — travel approvals / desk SLA / quote + passport expiry
                tres = await run_travel_reminders()
                if any(v for k, v in tres.items() if k != "skipped"):
                    logger.info("[travel-reminders] %s", tres)
                from routes.procurement_payreq import run_payment_reminders  # pt.518 — supplier payments waiting 3+ working days
                pyres = await run_payment_reminders()
                if pyres.get("sent"):
                    logger.info("[proc-payments] e-mailed %s payment reminder(s)", pyres["sent"])
                from routes.procurement_payreq import run_pay_nudge_backfill  # pt.566 — one-time 'ask Accounts for the payment' on POs issued earlier
                nbres = await run_pay_nudge_backfill()
                if nbres.get("count"):
                    logger.info("[proc-pay-nudge] one-time reminder sent on %s issued PO(s)", nbres["count"])
                from routes.procurement_paydue import run_due_reminders, run_unasked_summary  # pt.567
                dures = await run_due_reminders()
                if dures.get("sent"):
                    logger.info("[proc-pay-due] %s payment-due reminder(s) sent", dures["sent"])
                from routes.procurement_paydue import run_late_digest  # pt.568 — Javeed: payments waiting 5+ working days
                ltres = await run_late_digest()
                if ltres.get("sent"):
                    logger.info("[proc-late-pay] late-payments list sent to %s (%s payment(s))", ltres["sent"], ltres.get("count"))
                from routes.ticket_escalation import resend_open_asks_once  # pt.568 — Sameer's approval link sent again (once)
                from routes.procurement_paydue import run_slip_reminder  # pt.569 — Bimal: paid in one tap, reference + slip still missing
                slres = await run_slip_reminder()
                if slres.get("sent"):
                    logger.info("[proc-slip] slip reminder sent to %s person(s)", slres["sent"])
                rsres = await resend_open_asks_once()
                if any(isinstance(v, list) for v in rsres.values()):
                    logger.info("[ticket-resend] fresh approval links: %s", rsres)
                unres = await run_unasked_summary()
                if unres.get("sent"):
                    logger.info("[proc-unasked] Monday summary sent to %s (%s PO(s))", unres["sent"], unres.get("count"))
        except Exception as e:  # noqa: BLE001
            logger.error("[proc-aging] loop error: %s", e)
        await asyncio.sleep(3600)


# ─────────────────────────────── pt.322 — PO owner reminders ───────────────────────────────
PO_NUDGE_LOG = "proc_po_nudge_log"
PO_NUDGE_AFTER_WD = 2        # working days after final approval with no PO
PO_ESCALATE_AFTER_WD = 4     # … then also copy the Category Head(s), the requester's department head and the escalation contacts
PO_NUDGE_HOUR_UAE = 10   # pt.569 — owner rule: every morning reminder at 10:00 UAE, Mon–Sat


async def run_po_owner_reminders(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Every working day from 10:00 UAE: approved purchase requests still without a PO after 2 working days → WhatsApp + in-app to the
    category's PO owner(s) (else the Procurement team); from 4 working days the Category Head, the requester's department head and the
    escalation contacts are copied (pt.499 — department-wise, no longer a fixed Vibin + Javeed). Once per request per day."""
    from routes.procurement import get_settings
    settings = await get_settings()
    now = _now()
    now_uae = now + UAE
    if not force and (now_uae.weekday() == 6 or now_uae.hour < PO_NUDGE_HOUR_UAE):
        return {"skipped": True, "reason": "Sunday / before 10:00 UAE", "nudged": 0}
    day = now_uae.date().isoformat()
    results, nudged = [], 0
    q = {"status": "approved", "request_type": {"$in": [None, "purchase"]}, "$or": [{"po_id": None}, {"po_id": {"$exists": False}}]}
    async for pr in db.proc_requisitions.find(q, {"_id": 0, "history": 0}):
        since = _parse(pr.get("approved_at"))
        if not since:
            continue
        wd = round(working_seconds(since, now) / 86400.0, 1)
        if wd < PO_NUDGE_AFTER_WD:
            continue
        base = {"pr_id": pr["pr_id"], "number": pr.get("number"), "branch": pr.get("branch"), "category_id": pr.get("category_id"), "working_days": wd, "est_total": pr.get("est_total")}
        if not force and await db[PO_NUDGE_LOG].find_one({"pr_id": pr["pr_id"], "day": day}, {"_id": 1}):
            results.append({**base, "skipped": "already nudged today"})
            continue
        owners = await po_team(pr, settings)
        escalate = wd >= PO_ESCALATE_AFTER_WD
        people = list(owners)
        copied = []   # pt.514 — owner: "only the person who raises that PO" — no more copies to the Category Head / department head / Javeed
        if dry_run:
            results.append({**base, "escalated": escalate, "would_notify": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile"))} for p in people]})
            continue
        owner_names = ", ".join(_first(p.get("name")) for p in owners) or "the Procurement team"
        copied_names = " and ".join(_first(p.get("name")) for p in copied)
        head = f"🧾 PO still pending · {pr.get('number')} · {pr.get('branch')} · {fx.pr_money(pr)}"
        lead = (f"Fully approved on {_ddmmyyyy(pr.get('approved_at'))} — {wd:g} working days ago — and no purchase order has been raised yet."
                + ((f" Copied to {copied_names} because it has waited over {PO_ESCALATE_AFTER_WD} working days (PO owner: {owner_names})." if copied_names else f" Waiting over {PO_ESCALATE_AFTER_WD} working days (PO owner: {owner_names}).") if escalate else " Please raise the PO today."))
        wa = f"{head} | {lead} | Create the PO: {pr_link(pr['pr_id'])}"
        rows = await _dispatch(kind="po_owner_nudge", pr=pr, people=people, wa_text=wa, subject=f"[Nishka One] {pr.get('number')} approved {wd:g} working days ago — PO not raised",
                               html=_html(head, lead, _pr_rows(pr), "Create purchase order", pr_link(pr["pr_id"]), "#B45309" if not escalate else "#C1121F"), settings=settings,
                               notif_title=f"🧾 PO pending {wd:g} working days · {pr.get('number')}", notif_type="proc_po_owner_nudge", stage="approved")
        await db[PO_NUDGE_LOG].insert_one({"log_id": str(uuid.uuid4()), **base, "day": day, "at": _iso(now), "by": requested_by or "scheduler", "escalated": escalate, "recipients": rows})
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"po_nudge": {"at": _iso(now), "working_days": wd, "escalated": escalate, "recipients": [r["employee_id"] for r in rows]}},
                                                                       "$push": {"history": {"at": _iso(now), "by": SYSTEM, "action": "po_nudge",
                                                                                             "note": f"No PO after {wd:g} working days — reminded {', '.join(r['name'] for r in rows) or 'nobody'}{(' (escalated to ' + copied_names + ')') if copied_names else ''}"}}})
        nudged += 1
        results.append({**base, "escalated": escalate, "nudged": rows})
    return {"day": day, "checked": len(results), "nudged": nudged, "dry_run": dry_run, "results": results, "ran_at": _iso(now),
            "rule": f"after {PO_NUDGE_AFTER_WD} working days · escalate after {PO_ESCALATE_AFTER_WD} · daily from {PO_NUDGE_HOUR_UAE:02d}:00 UAE (Mon–Sat)"}


# ─────────────────────────────── pt.378 — PO copy missing reminder ───────────────────────────────
PO_COPY_LOG = "proc_po_copy_nudge_log"
PO_COPY_AFTER_HOURS = 18     # "the next day": recorded yesterday, nudged from 10:00 UAE today
PO_COPY_MAX_NUDGES = 3       # then it stops nagging — the 3rd one copies the Category Head + requester's department head


async def run_po_copy_reminders(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Every day from 10:00 UAE (Mon–Sat): a PO recorded in the ERP (external_po) with NO 'po' attachment since yesterday → WhatsApp + in-app
    to whoever recorded it. Once per request per day, at most PO_COPY_MAX_NUDGES times; the last one copies po_escalation_people (pt.499)."""
    from routes.procurement import get_settings
    settings = await get_settings()
    now = _now()
    now_uae = now + UAE
    if not force and (now_uae.weekday() == 6 or now_uae.hour < PO_NUDGE_HOUR_UAE):
        return {"skipped": True, "reason": "Sunday / before 10:00 UAE", "nudged": 0}
    day = now_uae.date().isoformat()
    results, nudged = [], 0
    q = {"external_po.po_number": {"$exists": True}, "status": {"$nin": ["closed", "cancelled", "rejected", "draft"]}}
    async for pr in db.proc_requisitions.find(q, {"_id": 0, "history": 0}):
        ext = pr.get("external_po") or {}
        if any(a.get("kind") == "po" for a in pr.get("attachments") or []):
            continue
        at = _parse(ext.get("at"))
        if not at:
            continue
        hours = round((now - at).total_seconds() / 3600, 1)
        if hours < PO_COPY_AFTER_HOURS:
            continue
        prior = (pr.get("po_copy_nudge") or {}).get("count") or 0
        base = {"pr_id": pr["pr_id"], "number": pr.get("number"), "po_number": ext.get("po_number"), "supplier": ext.get("supplier_name"), "branch": pr.get("branch"),
                "recorded_at": ext.get("at"), "recorded_by": (ext.get("by") or {}).get("name"), "hours": hours, "prior_nudges": prior}
        if prior >= PO_COPY_MAX_NUDGES:
            results.append({**base, "skipped": f"already reminded {prior}× — stopped"})
            continue
        if not force and await db[PO_COPY_LOG].find_one({"pr_id": pr["pr_id"], "day": day}, {"_id": 1}):
            results.append({**base, "skipped": "already nudged today"})
            continue
        rid = str((ext.get("by") or {}).get("employee_id") or "")
        people = await _contacts({"employee_id": rid}) if rid else []
        final = prior + 1 >= PO_COPY_MAX_NUDGES
        copied = []
        if final:  # pt.499 — department-wise (Category Head + requester's department head), no longer always Vibin
            seen = {p["employee_id"] for p in people}
            copied = [p for p in await po_escalation_people(pr, settings) if p["employee_id"] not in seen]
            people += copied
        if not people:
            results.append({**base, "skipped": "recorder not found / inactive"})
            continue
        if dry_run:
            results.append({**base, "would_notify": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile"))} for p in people], "final": final})
            continue
        n = prior + 1
        copied_names = " and ".join(_first(p.get("name")) for p in copied) or "your heads"
        head = f"📎 PO copy missing · {pr.get('number')} · {ext.get('po_number')}" + (f" · {ext.get('supplier_name')}" if ext.get("supplier_name") else "")
        lead = (f"You recorded PO {ext.get('po_number')} on {_ddmmyyyy(ext.get('at'))} without attaching the PO copy. Reply to this message with a photo or PDF of the PO and it is attached automatically, "
                f"or open the request and attach it (Attach → PO copy) — Accounts need it for the three-way match before paying." + (f" Reminder #{n} — copied to {copied_names}; no further reminders after this." if final else f" Reminder #{n} of {PO_COPY_MAX_NUDGES}." if n > 1 else ""))
        wa = f"{head} | {lead} | Or attach it here: {pr_link(pr['pr_id'])}"
        rows = await _dispatch(kind="po_copy_nudge", pr=pr, people=people, wa_text=wa, subject=f"[Nishka One] {pr.get('number')} — PO copy for {ext.get('po_number')} not attached",
                               html=_html(head, lead, _pr_rows(pr) + [("PO", f"{ext.get('po_number')} · {ext.get('supplier_name') or '—'} · {_money(ext.get('total'))}")], "Attach the PO copy", pr_link(pr["pr_id"]), "#B45309" if not final else "#C1121F"),
                               settings=settings, notif_title=f"📎 Attach the PO copy · {pr.get('number')}", notif_type="proc_po_copy_nudge", stage=pr.get("status"))
        await db[PO_COPY_LOG].insert_one({"log_id": str(uuid.uuid4()), **base, "day": day, "at": _iso(now), "by": requested_by or "scheduler", "n": n, "final": final, "recipients": rows})
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"po_copy_nudge": {"at": _iso(now), "count": n, "final": final, "recipients": [r["employee_id"] for r in rows]}},
                                                                       "$push": {"history": {"at": _iso(now), "by": SYSTEM, "action": "po_copy_nudge",
                                                                                             "note": f"PO copy for {ext.get('po_number')} still not attached — reminded {', '.join(r['name'] for r in rows) or 'nobody'} (#{n})"}}})
        nudged += 1
        results.append({**base, "nudged": rows, "n": n, "final": final})
    return {"day": day, "checked": len(results), "nudged": nudged, "dry_run": dry_run, "results": results, "ran_at": _iso(now),
            "rule": f"PO recorded without a copy for {PO_COPY_AFTER_HOURS} h → recorder reminded daily from {PO_NUDGE_HOUR_UAE:02d}:00 UAE (Mon–Sat), max {PO_COPY_MAX_NUDGES}; the last copies HOD Supply Chain"}




# ─────────────────────────────── delivery reminders (pt.277) ───────────────────────────────
PO_OPEN = ("issued", "partially_received")
DELIVERY_LEAD_DAYS = 2
DELIVERY_LOG = "proc_delivery_log"
deliveries_router = APIRouter(prefix="/api/procurement/deliveries", tags=["Procurement"])


def lead_days(settings: dict) -> int:
    try:
        return max(0, int(settings.get("delivery_lead_days") if settings.get("delivery_lead_days") is not None else DELIVERY_LEAD_DAYS))
    except (TypeError, ValueError):
        return DELIVERY_LEAD_DAYS


def po_link(po_id: str) -> str:
    return f"{_base_url()}/api/portal?page=procurement&route=/purchase-orders/{po_id}"


def _po_date(s) -> Optional[datetime.date]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).date()
    except Exception:
        try:
            return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
        except Exception:
            return None


def _received_pct(po: dict) -> float:
    ordered = sum(float(l.get("qty") or 0) for l in po.get("lines") or []) or 0
    received = sum(float(l.get("received_qty") or 0) for l in po.get("lines") or [])
    return round(received / ordered * 100, 1) if ordered else 0.0


def _po_lines_brief(po: dict, n: int = 3) -> str:
    ls = po.get("lines") or []
    out = "; ".join(f"{l.get('description')} × {float(l.get('qty') or 0):g}{(' ' + l['unit']) if l.get('unit') else ''}" for l in ls[:n])
    return out + (f" (+{len(ls) - n} more)" if len(ls) > n else "")


async def delivery_recipients(po: dict, settings: dict, heads: dict) -> list:
    """Store manager of the PO's branch (its director when no manager is set), the requester and the
    NAMED procurement team (pt.291 — no department / COO fallback: delivery reminders never fan out)."""
    h = heads.get(str(po.get("branch") or "").upper()) or {}
    ids = [x for x in (h.get("manager_id") or h.get("director_id"), str((po.get("requested_by") or {}).get("employee_id") or "")) if x]
    # pt.320 — the category's named PO owners replace the Procurement team when set
    pr_cat = (await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1}) or {}).get("category_id") if po.get("pr_id") else None
    team_ids = await po_issuer_ids_for(pr_cat) or [str(x) for x in (settings.get("procurement_ids") or []) if str(x)]
    people = await _contacts({"employee_id": {"$in": ids + team_ids}}) if (ids or team_ids) else []
    seen, out = set(), []
    for p in people:
        if p["employee_id"] not in seen:
            seen.add(p["employee_id"])
            out.append(p)
    return out


def delivery_messages(po: dict, kind: str, days: int) -> tuple:
    sup = (po.get("supplier") or {}).get("name") or "supplier"
    exp = _ddmmyyyy(po.get("expected_delivery"))
    pct = _received_pct(po)
    rec = f" · {pct:g}% received so far" if pct else ""
    if kind == "delivery_due":
        when = "TODAY" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
        head = f"📦 Delivery due {when} · {po.get('number')} · {po.get('branch')}"
        lead = f"{sup} is expected to deliver on {exp}{rec}. Be ready to receive and post the GRN in Procurement."
        tone = "#0F6E9E"
    else:
        head = f"⚠️ Delivery overdue · {po.get('number')} · {po.get('branch')}"
        lead = f"{sup} was due on {exp} — {days} day{'s' if days != 1 else ''} ago — and the goods are not fully received{rec}. Chase the supplier or update the expected date."
        tone = "#DC2626"
    wa = f"{head} | {lead} | Items: {_po_lines_brief(po)} | Open PO: {po_link(po['po_id'])}"
    subject = f"[Nishka One] {head}"
    rows = [("Purchase order", po.get("number", "")), ("Supplier", sup), ("Store", po.get("branch", "")), ("Expected delivery", exp),
            ("Order value", fx.doc_money(po)), ("Received", f"{pct:g}%"), ("Items", _po_lines_brief(po, 5) or "—"), ("Requested by", (po.get("requested_by") or {}).get("name", ""))]
    return wa, subject, _html(head, lead, rows, "Open purchase order", po_link(po["po_id"]), tone)


def delivery_state(po: dict, today: Optional[datetime.date] = None, lead: int = DELIVERY_LEAD_DAYS) -> dict:
    """{expected, days_to_due (negative = overdue), kind: delivery_due|delivery_overdue|None, reminded, reminders}"""
    today = today or (_now() + UAE).date()
    exp = _po_date(po.get("expected_delivery"))
    rem = po.get("delivery_reminders") or {}
    if not exp or po.get("status") not in PO_OPEN:
        return {"expected": exp.isoformat() if exp else None, "days_to_due": None, "kind": None, "reminded": False, "reminders": rem}
    delta = (exp - today).days
    kind = "delivery_overdue" if delta < 0 else "delivery_due" if delta <= lead else None
    reminded = bool(kind and rem.get(kind, {}).get("expected") == exp.isoformat())
    return {"expected": exp.isoformat(), "days_to_due": delta, "kind": kind, "reminded": reminded, "reminders": rem}


async def run_delivery_reminders(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """T-N 'delivery due' reminder + 'overdue, not received' nudge — once per PO per expected date."""
    from routes.procurement import get_settings
    settings = await get_settings()
    lead = lead_days(settings)
    if not settings.get("delivery_reminders_enabled", True) and not force:
        return {"skipped": True, "reason": "disabled", "lead_days": lead}
    now = _now()
    today = (now + UAE).date()
    heads = await branch_heads()
    checked, results = 0, []
    async for po in db.proc_purchase_orders.find({"status": {"$in": list(PO_OPEN)}, "expected_delivery": {"$nin": [None, ""]}}, {"_id": 0, "history": 0}):
        checked += 1
        st = delivery_state(po, today, lead)
        if not st["kind"]:
            continue
        base = {"po_id": po["po_id"], "number": po.get("number"), "branch": po.get("branch"), "supplier": (po.get("supplier") or {}).get("name"), "expected": st["expected"],
                "days_to_due": st["days_to_due"], "kind": st["kind"], "received_pct": _received_pct(po)}
        if st["reminded"]:
            results.append({**base, "skipped": "already reminded"})
            continue
        people = await delivery_recipients(po, settings, heads)
        if dry_run:
            results.append({**base, "would_notify": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile")), "has_email": bool(p.get("email"))} for p in people]})
            continue
        wa, subject, html = delivery_messages(po, st["kind"], abs(st["days_to_due"]))
        pseudo_pr = {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch"), "status": po.get("status")}
        rows = await _dispatch(kind=st["kind"], pr=pseudo_pr, people=people, wa_text=wa, subject=subject, html=html, settings=settings,
                               notif_title=wa.split(" | ")[0][:80], notif_type=f"proc_{st['kind']}", stage=po.get("status"), po=po)
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {
            "$set": {f"delivery_reminders.{st['kind']}": {"expected": st["expected"], "at": _iso(now), "by": requested_by or "scheduler", "recipients": [r["employee_id"] for r in rows]}},
            "$push": {"history": {"at": _iso(now), "by": SYSTEM, "action": st["kind"], "note": f"Reminder sent to {', '.join(r['name'] for r in rows) or 'nobody'} (expected {_ddmmyyyy(st['expected'])})"}}})
        await db[DELIVERY_LOG].insert_one({"log_id": str(uuid.uuid4()), **base, "at": _iso(now), "by": requested_by or "scheduler", "recipients": rows})
        results.append({**base, "sent": rows})
    out = {"checked": checked, "due": len(results), "sent": sum(1 for r in results if r.get("sent") is not None), "dry_run": dry_run, "lead_days": lead,
           "results": results, "ran_at": _iso(now), "today": today.isoformat()}
    if not dry_run:
        await db.proc_settings.update_one({"key": "main"}, {"$set": {"delivery_last_run": {"at": _iso(now), "checked": checked, "due": out["due"], "sent": out["sent"], "by": requested_by or "scheduler"}}}, upsert=True)
    return out


async def deliveries_overview(scope: dict, settings: dict, horizon_days: int = 7) -> dict:
    """Open POs with an expected date: overdue + due within `horizon_days` (dashboard card)."""
    today = (_now() + UAE).date()
    lead = lead_days(settings)
    rows = []
    async for po in db.proc_purchase_orders.find({**scope, "status": {"$in": list(PO_OPEN)}, "expected_delivery": {"$nin": [None, ""]}}, {"_id": 0, "history": 0}):
        st = delivery_state(po, today, lead)
        if st["days_to_due"] is None or st["days_to_due"] > horizon_days:
            continue
        rows.append({"po_id": po["po_id"], "number": po.get("number"), "branch": po.get("branch"), "supplier": (po.get("supplier") or {}).get("name"), "expected": st["expected"],
                     "days_to_due": st["days_to_due"], "state": "overdue" if st["days_to_due"] < 0 else "due", "received_pct": _received_pct(po), "total": po.get("total"),
                     "reminded": st["reminded"], "requested_by": (po.get("requested_by") or {}).get("name")})
    rows.sort(key=lambda r: r["days_to_due"])
    return {"rows": rows, "overdue": sum(1 for r in rows if r["state"] == "overdue"), "due_soon": sum(1 for r in rows if r["state"] == "due"),
            "horizon_days": horizon_days, "lead_days": lead, "enabled": bool(settings.get("delivery_reminders_enabled", True)), "last_run": settings.get("delivery_last_run")}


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
    from routes.procurement import _visible_scope
    vis = await _visible_scope(actor, caps)  # pt.532 — the aging list follows request visibility (007 / Finance: all)
    async for pr in db.proc_requisitions.find({"status": {"$in": list(STAGES)}, **({"$and": [vis]} if vis else {})}, {"_id": 0, "history": 0}):
        info = aging_info(pr, settings, now)
        rows.append({"pr_id": pr["pr_id"], "number": pr.get("number"), "branch": pr.get("branch"), "status": pr["status"], "stage_label": STAGE_LABEL.get(pr["status"]),
                     "est_total": pr.get("est_total"), "requested_by": pr.get("requested_by"), **info})
    rows.sort(key=lambda r: -r["aging_days"])
    return {"limit_working_days": float(settings.get("aging_working_days") or 2), "enabled": bool(settings.get("aging_enabled", True)),
            "aging": [r for r in rows if r["is_aging"]], "pending": rows, "last_run": settings.get("aging_last_run"),
            "cc_ids": [str(x) for x in (settings.get("aging_cc_ids") or ["007"])],
            "rule": f"over {float(settings.get('aging_working_days') or 2):g} working days → approver(s) + requester reminded; repeats every {float(settings.get('aging_working_days') or 2):g} working days while stuck; reminder #2 copies the approver's manager / HOD; reminder #3+ also copies {', '.join(str(x) for x in (settings.get('aging_cc_ids') or ['007']))}",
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


# ─────────────────────────────── delivery reminder endpoints (pt.277) ───────────────────────────────
@deliveries_router.get("/status")
async def deliveries_status(request: Request, horizon_days: int = 7):
    """Overdue + due-soon POs in the caller's store scope, reminder flags and the last scheduler run."""
    from routes.procurement import _ctx, _branch_filter, _po_scope_filter
    actor, settings, caps = await _ctx(request)
    scope, vis = _branch_filter(actor, caps), await _po_scope_filter(actor, caps)  # pt.532
    out = await deliveries_overview({"$and": [scope, vis]} if vis else scope, settings, max(1, min(horizon_days, 60)))
    out["schedule"] = f"hourly, 08:00–20:00 UAE · due reminder T-{out['lead_days']} · overdue nudge the day after · once per PO per expected date"
    return out


@deliveries_router.post("/run-now")
async def deliveries_run_now(body: RunIn, request: Request):
    actor, settings, caps = await _gate(request)
    return await run_delivery_reminders(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@deliveries_router.get("/log")
async def deliveries_log(request: Request, limit: int = 100):
    await _gate(request)
    rows = await db[DELIVERY_LOG].find({}, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 500)))
    return {"log": rows}


# ─────────────────────────────── pt.280 — approver test · hold expiry · Monday overstock digest ───────────────────────────────
HOLDS = "proc_reorder_holds"
DIGEST_LOG = "proc_digest_log"


SHORT_LINKS = "proc_short_links"
links_router = APIRouter(prefix="/api/procurement", tags=["Procurement"])


async def short_link(url: str) -> str:
    """WhatsApp-friendly short URL → 302 to the (long) portal deep link."""
    import secrets
    code = secrets.token_urlsafe(6)
    await db[SHORT_LINKS].insert_one({"code": code, "url": url, "at": _iso(_now()), "hits": 0})
    return f"{_base_url()}/api/procurement/go/{code}"


@links_router.get("/open/{target}")
async def open_procurement_link(target: str, request: Request, act: str = "", scan_id: str = ""):
    """pt.499 — every procurement alert link: phone → app screen, computer → portal (public; the landing page asks for login)."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(open_target(target, request.headers.get("user-agent") or "", act, scan_id), status_code=302)


@links_router.get("/go/{code}")
async def follow_short_link(code: str):
    from fastapi.responses import RedirectResponse
    row = await db[SHORT_LINKS].find_one_and_update({"code": code}, {"$inc": {"hits": 1}}, projection={"_id": 0, "url": 1})
    if not row:
        raise HTTPException(status_code=404, detail="Link not found")
    return RedirectResponse(row["url"], status_code=302)


async def _raise_pr_link(branch: str, category: str, just: str, extra: Optional[dict] = None) -> str:
    """One-tap link → portal → embedded Procurement → New Requisition prefilled (login first if needed)."""
    from urllib.parse import urlencode, quote
    q = {"branch": branch, "stock_category": category, "line": f"Stock review – {category}", "justification": just, **(extra or {})}
    return await short_link(f"{_base_url()}/api/portal?page=procurement&route={quote('/requisitions/new?' + urlencode(q), safe='')}")


async def send_approver_test(settings: dict, actor: dict) -> dict:
    """'Approval alerts are live' to every named stage approver + the procurement team (dedup by employee)."""
    from routes.procurement import PR_STAGES, STAGE_LABELS
    people, roles = [], {}
    for st in PR_STAGES:
        if st == "pending_store_head":
            continue
        for p in await stage_approvers(st, settings):
            roles.setdefault(p["employee_id"], []).append(STAGE_LABELS.get(st, st).replace(" approval", ""))
            people.append(p)
    for p in await procurement_team(settings):
        roles.setdefault(p["employee_id"], []).append("Procurement team")
        people.append(p)
    head = "✅ Nishka One · Procurement approval alerts are live"
    rows = []
    for p in {x["employee_id"]: x for x in people}.values():
        role = " + ".join(dict.fromkeys(roles.get(p["employee_id"], [])))
        lead = (f"Hi {p['name'].split()[0].title()}, you are set up as {role} in the purchase-requisition chain "
                f"(Requester → Store Head → Cluster Head → Budget Controller → Operations Head → Finance → PO). From now on you will get a WhatsApp + e-mail like this one whenever a "
                f"requisition needs your action, when a PR is stuck for 2 working days, and for PO deliveries due / overdue. Please approve through the e-mail or open the portal "
                f"(app Home card or the portal inbox). This is a one-time test sent by {actor.get('name') or actor.get('employee_id')}.")
        wa = f"{head} | {lead} | Inbox: {_base_url()}/api/portal?page=procurement&route=/approvals"
        html = _html(head, lead, [("Your role", role), ("Sent by", actor.get("name") or "")], "Open approvals inbox", f"{_base_url()}/api/portal?page=procurement&route=/approvals", "#15803D")
        rows += await _dispatch(kind="approver_test", pr={"pr_id": None, "number": "TEST", "branch": ""}, people=[p], wa_text=wa, subject=f"[Nishka One] {head}", html=html,
                                settings=settings, notif_title="Procurement approval alerts are live", notif_type="proc_approver_test", ref=("procurement", "approvals"))
        rows[-1]["role"] = role
    await db.proc_settings.update_one({"key": "main"}, {"$set": {"approver_test_last": {"at": _iso(_now()), "by": actor.get("employee_id"), "count": len(rows)}}}, upsert=True)
    return {"sent": len(rows), "recipients": rows, "at": _iso(_now())}


async def run_hold_expiry(force: bool = False, dry_run: bool = False) -> dict:
    """Lift reorder holds whose `until` date has passed (UAE) and tell the procurement team; once per UAE day."""
    from routes.procurement import get_settings
    settings = await get_settings()
    today = (_now() + UAE).date()
    if not force and settings.get("hold_expiry_last_run") == today.isoformat():
        return {"skipped": True, "reason": "already ran today", "expired": 0}
    lapsed = await db[HOLDS].find({"active": True, "until": {"$nin": [None, ""], "$lt": today.isoformat()}}, {"_id": 0}).to_list(200)
    team = await procurement_team(settings)
    out = []
    for h in lapsed:
        if not dry_run:
            await db[HOLDS].update_one({"hold_id": h["hold_id"]}, {"$set": {"active": False, "released_at": _iso(_now()), "released_by": SYSTEM, "release_reason": "expired"}})
            head = f"⏰ Reorder hold lapsed · {h['category']} · {h['branch']}"
            lead = (f"The hold placed by {h.get('by_name') or h.get('by')} on {_ddmmyyyy(str(h.get('at'))[:10])} ran until {_ddmmyyyy(h['until'])} and has lifted itself — "
                    f"reorders for {h['category']} at {h['branch']} are allowed again." + (f" Note was: “{h['note']}”." if h.get("note") else "") + " Re-hold it from Stock Turn if the overstock is still there.")
            link = f"{_base_url()}/api/portal?page=procurement&route=/holds"
            wa = f"{head} | {lead} | Holds: {link}"
            rows = await _dispatch(kind="hold_expired", pr={"pr_id": None, "number": h["category"], "branch": h["branch"]}, people=team, wa_text=wa, subject=f"[Nishka One] {head}",
                                   html=_html(head, lead, [("Store", h["branch"]), ("Category", h["category"]), ("Held by", h.get("by_name") or ""), ("Until", _ddmmyyyy(h["until"]))], "Open holds report", link, "#B45309"),
                                   settings=settings, notif_title=head[:80], notif_type="proc_hold_expired", ref=("reorder_hold", h["hold_id"]))
            out.append({**h, "notified": rows})
        else:
            out.append({**h, "would_notify": [p["name"] for p in team]})
    if not dry_run:
        await db.proc_settings.update_one({"key": "main"}, {"$set": {"hold_expiry_last_run": today.isoformat()}}, upsert=True)
    return {"expired": len(out), "holds": out, "dry_run": dry_run, "today": today.isoformat()}


async def overstock_rows(days: int = 30, top_n: int = 5) -> dict:
    """Chain-wide Stock Turn for the last `days` days → categories where avg stock exceeds the proposal, worst first."""
    from routes.sales_dashboard.stock_turn import get_stock_turn_report
    to_d = (_now() + UAE).date()
    from_d = to_d - timedelta(days=days - 1)
    rep = await get_stock_turn_report(employee_id="superadmin", from_date=from_d.isoformat(), to_date=to_d.isoformat(), branch=None, category=None, refresh=False)
    holds = {(h["branch"], h["category"]): h for h in await db[HOLDS].find({"active": True}, {"_id": 0}).to_list(500)}
    goals = rep.get("turn_goals") or {}
    rows = []
    for b in rep.get("branches") or []:
        for c in b.get("categories") or []:
            wt_ok = (c.get("proposal_stock_wt") or 0) > 0 and c.get("unit") in ("g", "ct")
            avg = c.get("avg_stock_wt") if wt_ok else c.get("avg_stock_pcs")
            prop = c.get("proposal_stock_wt") if wt_ok else c.get("proposal_stock_pcs")
            if not prop or not avg or avg <= prop:
                continue
            unit = c.get("unit") if wt_ok else "pcs"
            turn = c.get("stock_turn_wt") if wt_ok else c.get("stock_turn_pcs")
            h = holds.get((b["branch"], c["category"]))
            rows.append({"branch": b["branch"], "category": c["category"], "avg": round(avg, 1), "proposal": round(prop, 1), "excess": round(avg - prop, 1),
                         "excess_pct": round((avg / prop - 1) * 100, 1), "unit": unit, "turn": turn, "goal": c.get("turn_goal") or goals.get("jewellery_turn") or 4,
                         "on_hold": bool(h), "hold_until": (h or {}).get("until")})
    rows.sort(key=lambda r: (r["excess_pct"], r["excess"]), reverse=True)
    return {"from": from_d.isoformat(), "to": to_d.isoformat(), "rows": rows[:top_n], "total_overstocked": len(rows)}


async def _digest_messages(data: dict, first_name: str) -> tuple:
    fmt = lambda v: "—" if v is None else f"{v:,.1f}" if isinstance(v, float) else f"{v:,}"  # noqa: E731
    head = f"📦 Monday overstock digest · {_ddmmyyyy(data['from'])}–{_ddmmyyyy(data['to'])}"
    if not data["rows"]:
        lead = f"Good morning {first_name} — no category is above its proposal stock in the last 30 days. Nothing to reorder-review this week."
        return f"{head} | {lead}", f"[Nishka One] {head}", _html(head, lead, [], "Open Stock Turn", f"{_base_url()}/api/portal?page=stock-turn", "#15803D"), []
    lines, table = [], []
    for i, r in enumerate(data["rows"], 1):
        just = (f"Overstock digest {_ddmmyyyy(data['from'])}–{_ddmmyyyy(data['to'])} · {r['category']} @ {r['branch']}: avg stock {fmt(r['avg'])} {r['unit']} vs proposal "
                f"{fmt(r['proposal'])} {r['unit']} (+{r['excess_pct']:g}%), turn {fmt(r['turn'])}× vs goal {r['goal']}×.")
        link = await _raise_pr_link(r["branch"], r["category"], just, {"status": "Overstocked", "turn": r["turn"] if r["turn"] is not None else "", "goal": r["goal"], "avg_stock": r["avg"], "proposal": r["proposal"], "unit": r["unit"], "from": data["from"], "to": data["to"]})
        hold = f" ⏸ on hold{(' till ' + _ddmmyyyy(r['hold_until'])) if r.get('hold_until') else ''}" if r["on_hold"] else ""
        lines.append(f"{i}. {r['category']} @ {r['branch']}: avg {fmt(r['avg'])} vs proposal {fmt(r['proposal'])} {r['unit']} (+{r['excess_pct']:g}%), turn {fmt(r['turn'])}×{hold} → Raise PR: {link}")
        table.append((f"{i}. {r['category']} · {r['branch']}", f"avg {fmt(r['avg'])} vs proposal {fmt(r['proposal'])} {r['unit']} (+{r['excess_pct']:g}%) · turn {fmt(r['turn'])}× vs {r['goal']}×{hold} · <a href='{link}'>Raise PR</a>"))
    lead = f"Good morning {first_name} — top {len(data['rows'])} of {data['total_overstocked']} overstocked categor{'y' if data['total_overstocked'] == 1 else 'ies'} (avg stock above proposal, last 30 days). Tap a link to raise a review PR."
    wa = f"{head} | {lead} | " + " | ".join(lines)
    return wa, f"[Nishka One] {head}", _html(head, lead, table, "Open Stock Turn", f"{_base_url()}/api/portal?page=stock-turn", "#B45309"), lines


async def run_overstock_digest(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Monday HH:00 UAE (Settings digest_hour_uae) once per ISO week → recipients in Settings digest_ids."""
    from routes.procurement import get_settings
    settings = await get_settings()
    now_uae = _now() + UAE
    week = f"{now_uae.isocalendar()[0]}-W{now_uae.isocalendar()[1]:02d}"
    if not force:
        if not settings.get("overstock_digest_enabled", True):
            return {"skipped": True, "reason": "disabled"}
        if now_uae.weekday() != 0 or now_uae.hour < int(settings.get("digest_hour_uae") or 10):
            return {"skipped": True, "reason": "not Monday digest hour"}
        if (settings.get("digest_last_sent") or {}).get("week") == week:
            return {"skipped": True, "reason": "already sent this week"}
    ids = [str(x) for x in (settings.get("digest_ids") or []) if str(x)]
    people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
    if not people:
        people = await procurement_team(settings)
    data = await overstock_rows(30, int(settings.get("digest_top_n") or 5))
    if dry_run:
        wa, _s, _h, lines = await _digest_messages(data, "there")
        return {"dry_run": True, "week": week, **data, "would_notify": [{"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile"))} for p in people], "preview": lines or [wa]}
    rows = []
    for p in people:
        wa, subject, html, _lines = await _digest_messages(data, (p.get("name") or "").split()[0].title() or "there")
        rows += await _dispatch(kind="overstock_digest", pr={"pr_id": None, "number": week, "branch": ""}, people=[p], wa_text=wa, subject=subject, html=html, settings=settings,
                                notif_title=f"Monday overstock digest · {len(data['rows'])} categor{'y' if len(data['rows']) == 1 else 'ies'}", notif_type="proc_overstock_digest", ref=("stock_turn", week))
    await db[DIGEST_LOG].insert_one({"log_id": str(uuid.uuid4()), "week": week, "at": _iso(_now()), "by": requested_by or "scheduler", "rows": data["rows"], "recipients": rows})
    await db.proc_settings.update_one({"key": "main"}, {"$set": {"digest_last_sent": {"week": week, "at": _iso(_now()), "by": requested_by or "scheduler", "count": len(rows), "categories": len(data["rows"])}}}, upsert=True)
    return {"sent": len(rows), "week": week, **data, "recipients": rows}


@deliveries_router.get("/digest/status")
async def digest_status(request: Request):
    actor, settings, caps = await _gate(request)
    return {"enabled": bool(settings.get("overstock_digest_enabled", True)), "hour_uae": int(settings.get("digest_hour_uae") or 10), "top_n": int(settings.get("digest_top_n") or 5),
            "recipient_ids": settings.get("digest_ids") or [], "last_sent": settings.get("digest_last_sent"), "hold_expiry_last_run": settings.get("hold_expiry_last_run"),
            "approver_test_last": settings.get("approver_test_last"), "schedule": f"Every Monday {int(settings.get('digest_hour_uae') or 10):02d}:00 UAE · top {int(settings.get('digest_top_n') or 5)} overstocked categories · last 30 days"}


@deliveries_router.post("/digest/run-now")
async def digest_run_now(body: RunIn, request: Request):
    actor, settings, caps = await _gate(request)
    return await run_overstock_digest(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@deliveries_router.post("/holds/expire-now")
async def holds_expire_now(body: RunIn, request: Request):
    await _gate(request)
    return await run_hold_expiry(force=True, dry_run=bool(body.dry_run))


# pt.322 — PO owner reminder endpoints
@deliveries_router.get("/po-nudges/status")
async def po_nudges_status(request: Request):
    await _gate(request)
    last = await db[PO_NUDGE_LOG].find({}, {"_id": 0}).sort("at", -1).limit(20).to_list(20)
    preview = await run_po_owner_reminders(force=True, dry_run=True)
    return {"rule": preview["rule"], "pending": [r for r in preview["results"] if "would_notify" in r], "recent": last}


@deliveries_router.post("/po-nudges/run-now")
async def po_nudges_run_now(body: RunIn, request: Request):
    actor, settings, caps = await _gate(request)
    return await run_po_owner_reminders(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


# pt.378 — PO copy reminder endpoints
@deliveries_router.get("/po-copy-nudges/status")
async def po_copy_nudges_status(request: Request):
    await _gate(request)
    last = await db[PO_COPY_LOG].find({}, {"_id": 0}).sort("at", -1).limit(20).to_list(20)
    preview = await run_po_copy_reminders(force=True, dry_run=True)
    return {"rule": preview["rule"], "pending": [r for r in preview["results"] if "would_notify" in r], "recent": last}


@deliveries_router.post("/po-copy-nudges/run-now")
async def po_copy_nudges_run_now(body: RunIn, request: Request):
    actor, settings, caps = await _gate(request)
    return await run_po_copy_reminders(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))
