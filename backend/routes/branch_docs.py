"""pt.493 — store licences in Branch Management: each store's e-mail, phone, Trade licence, Ejari and labour card (number ·
issue date · expiry date · scanned copy) plus one company TRN (the same one printed on POs). Renewal alerts start 2 months
before expiry — 60 / 30 / 14 / 7 days, on the day, then weekly until the new expiry date is entered — to 007, the HR / admin
team (Email Settings → Store Licence Renewals) and that store's directors, by WhatsApp + e-mail + app bell."""
import asyncio
import html
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from database import db
from helpers import object_storage
from helpers.branch_scope import normalize_branch
from helpers.email_settings import get_scheduler, is_official_email, log_send, official_email
from helpers.fire_claim import already_fired, claim_fire, record_fire_result
from helpers.session_auth import actor_rank
from helpers.wa_text import chunk_texts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/branch-docs", tags=["Store licences"])

KINDS = {"trade_licence": "Trade licence", "ejari": "Ejari", "labour_card": "Labour card"}
STEPS = {"docs_ready": "Documents prepared", "fees_paid": "Fees paid", "submitted": "Application submitted"}  # pt.495 renewal checklist
SETTINGS = "branch_docs_settings"
DEFAULT_TEAM = ["036", "081"]  # Abhilash Vijayan · Bimal Kalarickal Chandy (Finance & Accounts)
STAGES = (60, 30, 14, 7, 0)
LEAD_DAYS = STAGES[0]
SCHED_KEY = "branch_doc_expiry"
ALERT_LOG = "branch_doc_alert_log"
FIRE_LOG = "branch_doc_fire_log"
OWNER = "007"
MAX_FILE = 10 * 1024 * 1024
FILE_TYPES = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
_task = None


def _today() -> date:
    return (datetime.now(timezone.utc) + timedelta(hours=4)).date()


def _ddmm(iso: Optional[str]) -> str:
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y") if iso else "—"


def _date(v, field: str) -> Optional[str]:
    s = str(v or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    raise HTTPException(status_code=400, detail=f"{field}: use a date like 25/12/2026")


def stage_for(days_left: int) -> Optional[str]:
    """60/30/14/7/0 before expiry (catch-up: the nearest milestone already reached), then one per full week after."""
    if days_left > LEAD_DAYS:
        return None
    if days_left >= 0:
        return str(min(s for s in STAGES if days_left <= s))
    weeks = (-days_left) // 7
    return "0" if weeks == 0 else f"exp{weeks}"


def doc_state(d: dict, today: date) -> dict:
    exp = d.get("expiry_date")
    if not exp:
        return {"status": "missing", "days_left": None}
    left = (date.fromisoformat(exp) - today).days
    return {"status": "expired" if left < 0 else "due" if left <= LEAD_DAYS else "ok", "days_left": left}


def _is_admin(actor: dict) -> bool:
    return actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() in {"hr", "coo", "chairman", "md"}


def _require_admin(request: Request) -> dict:
    actor = getattr(request.state, "auth_user", None) or {}
    if _is_admin(actor):
        return actor
    raise HTTPException(status_code=403, detail="Only HR, leadership or administrators can manage store licences")


async def get_doc_settings() -> dict:
    s = await db[SETTINGS].find_one({"key": "main"}, {"_id": 0}) or {}
    return {"team_ids": [str(x) for x in s.get("team_ids", DEFAULT_TEAM)], "pause_after_submit": bool(s.get("pause_after_submit", True))}


async def perms(request: Request) -> dict:
    """admin = HR / leadership / admin · edit = admin or the renewal team (036, 081) · read = edit or Portal Access to Branches / Licence Calendar."""
    actor = getattr(request.state, "auth_user", None) or {}
    eid = str(actor.get("employee_id") or "")
    cfg = await get_doc_settings()
    admin = _is_admin(actor)
    edit = admin or eid in cfg["team_ids"]
    read = edit
    if not read:
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "portal_access": 1}) or {}
        read = bool({"branches-admin", "licence-calendar"} & set(u.get("portal_access") or []))
    return {"actor": actor, "eid": eid, "admin": admin, "edit": edit, "read": read, "settings": cfg}


async def require(request: Request, level: str) -> dict:
    p = await perms(request)
    if not p[level]:
        raise HTTPException(status_code=403, detail={"admin": "Only HR, leadership or administrators can do this",
                                                      "edit": "Only the renewal team, HR or administrators can change store licences",
                                                      "read": "You do not have access to store licences"}[level])
    return p


async def _stores() -> List[dict]:
    q = {"master_type": "branch", "metadata.is_active": {"$ne": False}}
    return [m async for m in db.masters.find(q, {"_id": 0, "value": 1, "metadata": 1}).sort("value", 1)]


def steps_of(d: dict) -> dict:
    """Renewal steps belong to the expiry date they were ticked for — entering the renewed date starts a clean checklist."""
    rn = d.get("renewal") or {}
    ok = bool(d.get("expiry_date")) and rn.get("expiry_date") == d.get("expiry_date")
    return {k: ((rn.get("steps") or {}).get(k) if ok else None) for k in STEPS}


def _view(m: dict, today: date) -> dict:
    md = m.get("metadata") or {}
    docs = {}
    for k, label in KINDS.items():
        d = dict((md.get("docs") or {}).get(k) or {})
        f = d.pop("file", None) or {}
        st = steps_of(d)
        docs[k] = {"label": label, "number": d.get("number"), "issue_date": d.get("issue_date"), "expiry_date": d.get("expiry_date"),
                   "file_name": f.get("name"), "has_file": bool(f.get("path")), "steps": st, "steps_done": sum(1 for v in st.values() if v),
                   "submitted": bool(st["submitted"]), **doc_state(d, today)}
    return {"branch_id": md.get("branch_id"), "name": normalize_branch(m.get("value") or "") or m.get("value"), "email": md.get("email") or "",
            "phone": md.get("phone") or "", "address": md.get("address") or "", "map_url": md.get("map_url") or "", "docs": docs}


async def _master(branch_id: str) -> dict:
    m = await db.masters.find_one({"master_type": "branch", "metadata.branch_id": branch_id}, {"_id": 0, "value": 1, "metadata": 1})
    if not m:
        raise HTTPException(status_code=404, detail="Store not found")
    return m


async def _trn() -> str:
    from routes.procurement import get_settings
    return (await get_settings()).get("company_trn") or ""


async def snapshot() -> dict:
    t = _today()
    rows = [_view(m, t) for m in await _stores()]
    count = {s: sum(1 for r in rows for d in r["docs"].values() if d["status"] == s) for s in ("expired", "due", "missing", "ok")}
    return {"trn": await _trn(), "kinds": KINDS, "steps": STEPS, "today": t.isoformat(), "lead_days": LEAD_DAYS, "stages": list(STAGES), "branches": rows, "counts": count}


@router.get("")
async def list_docs(request: Request):
    p = await require(request, "read")
    team = [{"employee_id": u["employee_id"], "name": u.get("name")} async for u in
            db.users.find({"employee_id": {"$in": p["settings"]["team_ids"]}}, {"_id": 0, "employee_id": 1, "name": 1})]
    return {**await snapshot(), "can": {"edit": p["edit"], "admin": p["admin"]},
            "settings": {"pause_after_submit": p["settings"]["pause_after_submit"], "team": team}}


@router.put("/company")
async def save_company(request: Request, body: dict = Body(...)):
    actor = _require_admin(request)
    trn = re.sub(r"\D", "", str(body.get("trn") or ""))
    if len(trn) != 15:
        raise HTTPException(status_code=400, detail="A UAE TRN has 15 digits")
    await db.proc_settings.update_one({"key": "main"}, {"$set": {"key": "main", "company_trn": trn, "updated_at": datetime.now(timezone.utc).isoformat(),
                                                                 "updated_by": actor.get("employee_id")}}, upsert=True)
    return {"ok": True, "trn": trn}


@router.put("/settings")
async def save_settings(request: Request, body: dict = Body(...)):
    p = await require(request, "admin")
    st: Dict[str, object] = {"key": "main", "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": p["eid"]}
    if "pause_after_submit" in body:
        st["pause_after_submit"] = bool(body["pause_after_submit"])
    if "team_ids" in body:
        ids = sorted({str(x).strip() for x in (body.get("team_ids") or []) if str(x).strip()})
        found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
        if set(ids) - found:
            raise HTTPException(status_code=400, detail=f"Unknown or inactive employee ID: {', '.join(sorted(set(ids) - found))}")
        st["team_ids"] = ids
    await db[SETTINGS].update_one({"key": "main"}, {"$set": st}, upsert=True)
    return {"ok": True, "settings": await get_doc_settings()}


def build_set(body: dict, md: dict) -> Dict[str, object]:
    """$set for the fields present in body (e-mail, phone, docs.<kind>.number/issue_date/expiry_date); absent fields stay as saved."""
    st: Dict[str, object] = {}
    if "email" in body:
        em = str(body.get("email") or "").strip().lower()
        if em and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", em):
            raise HTTPException(status_code=400, detail="Store e-mail looks wrong")
        st["metadata.email"] = em
    if "phone" in body:
        st["metadata.phone"] = re.sub(r"[^\d+ ]", "", str(body.get("phone") or "")).strip()[:20]
    if "address" in body:  # pt.500
        st["metadata.address"] = re.sub(r"\s+", " ", str(body.get("address") or "")).strip()[:300]
    if "map_url" in body:  # pt.500 — a Google Maps link or "lat, lng" (information only — the punch-in pin is separate)
        mu = str(body.get("map_url") or "").strip()
        ll = re.fullmatch(r"(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)", mu)
        if ll:
            mu = f"https://maps.google.com/?q={ll.group(1)},{ll.group(2)}"
        elif mu and not re.fullmatch(r"https?://\S+", mu):
            raise HTTPException(status_code=400, detail="Map location: paste a Google Maps link or coordinates like 25.2048, 55.2708")
        st["metadata.map_url"] = mu[:500]
    for k, d in (body.get("docs") or {}).items():
        if k not in KINDS or not isinstance(d, dict):
            raise HTTPException(status_code=400, detail=f"Unknown document '{k}'")
        label, cur = KINDS[k], (md.get("docs") or {}).get(k) or {}
        new = {f: cur.get(f) for f in ("number", "issue_date", "expiry_date")}
        if "number" in d:
            new["number"] = str(d.get("number") or "").strip()[:60] or None
        if "issue_date" in d:
            new["issue_date"] = _date(d.get("issue_date"), f"{label} issue date")
        if "expiry_date" in d:
            new["expiry_date"] = _date(d.get("expiry_date"), f"{label} expiry date")
        if new["issue_date"] and new["expiry_date"] and new["expiry_date"] <= new["issue_date"]:
            raise HTTPException(status_code=400, detail=f"{label}: the expiry date must be after the issue date")
        st.update({f"metadata.docs.{k}.{f}": new[f] for f in ("number", "issue_date", "expiry_date") if f in d})
    return st


async def apply_set(branch_id: str, st: Dict[str, object], by: str):
    st = {**st, "metadata.docs_updated_at": datetime.now(timezone.utc).isoformat(), "metadata.docs_updated_by": by}
    await db.masters.update_one({"master_type": "branch", "metadata.branch_id": branch_id}, {"$set": st})
    from routes.branches import _bump_branches_cache
    _bump_branches_cache()


@router.put("/{branch_id}")
async def save_branch(branch_id: str, request: Request, body: dict = Body(...)):
    p = await require(request, "edit")
    st = build_set(body, (await _master(branch_id)).get("metadata") or {})
    if not st:
        raise HTTPException(status_code=400, detail="Nothing to save")
    await apply_set(branch_id, st, p["eid"])
    return {"ok": True, "branch": _view(await _master(branch_id), _today())}


@router.post("/{branch_id}/{kind}/step")
async def set_step(branch_id: str, kind: str, request: Request, body: dict = Body(...)):
    p = await require(request, "edit")
    step, done = str(body.get("step") or ""), bool(body.get("done", True))
    if kind not in KINDS or step not in STEPS:
        raise HTTPException(status_code=400, detail="Unknown document or step")
    d = (((await _master(branch_id)).get("metadata") or {}).get("docs") or {}).get(kind) or {}
    if not d.get("expiry_date"):
        raise HTTPException(status_code=400, detail="Enter the expiry date first")
    steps = {k: v for k, v in steps_of(d).items() if v}
    if done:
        steps[step] = {"by": p["eid"], "by_name": p["actor"].get("name") or p["eid"], "at": datetime.now(timezone.utc).isoformat()}
    else:
        steps.pop(step, None)
    await db.masters.update_one({"master_type": "branch", "metadata.branch_id": branch_id},
                                {"$set": {f"metadata.docs.{kind}.renewal": {"expiry_date": d["expiry_date"], "steps": steps}}})
    return {"ok": True, "branch": _view(await _master(branch_id), _today())}


@router.post("/{branch_id}/{kind}/file")
async def upload_file(branch_id: str, kind: str, request: Request, file: UploadFile = File(...)):
    actor = (await require(request, "edit"))["actor"]
    if kind not in KINDS:
        raise HTTPException(status_code=400, detail="Unknown document")
    await _master(branch_id)
    ctype = (file.content_type or "").lower()
    if ctype not in FILE_TYPES:
        raise HTTPException(status_code=400, detail="Upload a PDF or a photo (JPG / PNG)")
    data = await file.read()
    if not data or len(data) > MAX_FILE:
        raise HTTPException(status_code=400, detail="The file must be under 10 MB")
    path = f"{object_storage.APP_NAME}/branch-docs/{branch_id}/{kind}/{uuid.uuid4().hex}.{FILE_TYPES[ctype]}"
    if not await run_in_threadpool(object_storage.put_object, path, data, ctype):
        raise HTTPException(status_code=502, detail="Could not store the file — please try again")
    meta = {"path": path, "name": (file.filename or f"{kind}.{FILE_TYPES[ctype]}")[:120], "content_type": ctype, "size": len(data),
            "uploaded_at": datetime.now(timezone.utc).isoformat(), "uploaded_by": actor.get("employee_id")}
    await db.masters.update_one({"master_type": "branch", "metadata.branch_id": branch_id}, {"$set": {f"metadata.docs.{kind}.file": meta}})
    return {"ok": True, "file_name": meta["name"], "size": len(data)}


@router.get("/{branch_id}/{kind}/file")
async def get_file(branch_id: str, kind: str, request: Request):
    await require(request, "edit")
    f = (((await _master(branch_id)).get("metadata") or {}).get("docs") or {}).get(kind, {}).get("file") or {}
    if not f.get("path"):
        raise HTTPException(status_code=404, detail="No copy uploaded")
    res = await run_in_threadpool(object_storage.get_object, f["path"])
    if not res:
        raise HTTPException(status_code=502, detail="Could not read the file")
    safe = re.sub(r"[^\w.\- ]", "_", f.get("name") or "document")
    return Response(content=res[0], media_type=f.get("content_type") or res[1], headers={"Content-Disposition": f'inline; filename="{safe}"', "Cache-Control": "private, max-age=300"})


# ── alerts ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def _key(branch_id: str, kind: str, expiry: str, stage: str) -> str:
    return f"{branch_id}|{kind}|{expiry}|{stage}"


async def due_items(today: date) -> List[dict]:
    """Every store document whose next milestone is reached and not yet alerted (a new expiry date starts a fresh cycle).
    pt.495 — with 'pause after application submitted' ON, a submitted renewal is quiet until the expiry date passes."""
    pause = (await get_doc_settings())["pause_after_submit"]
    out = []
    for m in await _stores():
        v = _view(m, today)
        for k, d in v["docs"].items():
            st = stage_for(d["days_left"]) if d["days_left"] is not None else None
            if not st or (pause and d["submitted"] and d["days_left"] >= 0):
                continue
            key = _key(v["branch_id"], k, d["expiry_date"], st)
            if await db[ALERT_LOG].find_one({"key": key}, {"_id": 1}):
                continue
            out.append({"key": key, "store": v["name"], "branch_id": v["branch_id"], "kind": k, "label": d["label"], "number": d["number"],
                        "expiry_date": d["expiry_date"], "days_left": d["days_left"], "stage": st, "steps_done": d["steps_done"]})
    return sorted(out, key=lambda i: (i["days_left"], i["store"]))


def _when(i: dict) -> str:
    n = i["days_left"]
    if n < 0:
        return f"EXPIRED on {_ddmm(i['expiry_date'])} ({-n} day{'' if n == -1 else 's'} ago)"
    if n == 0:
        return f"expires TODAY ({_ddmm(i['expiry_date'])})"
    return f"expires {_ddmm(i['expiry_date'])} (in {n} day{'' if n == 1 else 's'})"


def _line(i: dict) -> str:
    done = i.get("steps_done") or 0
    return f"{i['store']} · {i['label']}{(' ' + i['number']) if i.get('number') else ''} {_when(i)}{f' · {done}/3 renewal steps done' if done else ''}"


def wa_texts(first: str, items: List[dict]) -> List[str]:
    head = f"Hi {first}. Store licence renewal{'s' if len(items) > 1 else ''} (renew at least 2 months before expiry): "
    return chunk_texts(head, [_line(i) for i in items], ". Please renew and enter the new dates in Nishka One → Branches → Licences & renewals.")


def email_html(first: str, items: List[dict]) -> str:
    rows = "".join(
        f"<tr><td style='padding:6px 10px;border-bottom:1px solid #eee'>{html.escape(i['store'])}</td><td style='padding:6px 10px;border-bottom:1px solid #eee'>{i['label']}</td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #eee'>{html.escape(i.get('number') or '—')}</td><td style='padding:6px 10px;border-bottom:1px solid #eee'>{_ddmm(i['expiry_date'])}</td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #eee;color:{'#B91C1C' if i['days_left'] < 0 else '#B45309'};font-weight:700'>"
        f"{'Expired ' + str(-i['days_left']) + ' d ago' if i['days_left'] < 0 else 'Today' if i['days_left'] == 0 else 'In ' + str(i['days_left']) + ' days'}</td></tr>" for i in items)
    return (f"<div style='font-family:Arial,sans-serif;color:#1E1B2E'><p>Hi {html.escape(first)},</p><p>These store documents need renewal — "
            f"renew at least <b>2 months before expiry</b>:</p><table style='border-collapse:collapse;font-size:13px'><tr style='background:#F8E8EC;color:#C04365'>"
            f"<th style='padding:6px 10px;text-align:left'>Store</th><th style='padding:6px 10px;text-align:left'>Document</th><th style='padding:6px 10px;text-align:left'>Number</th>"
            f"<th style='padding:6px 10px;text-align:left'>Expiry</th><th style='padding:6px 10px;text-align:left'>Status</th></tr>{rows}</table>"
            f"<p style='color:#6B7280;font-size:12px'>After renewing, enter the new dates in Nishka One → Branches → Licences &amp; renewals. "
            f"Reminders repeat at 60, 30, 14 and 7 days, on the expiry day, then weekly until the new date is entered.</p></div>")


async def build_plan(today: date) -> dict:
    from routes.otp_auth import _choose_otp_mobile
    from routes.sales_dashboard.targets import branch_directors
    items = await due_items(today)
    cfg = await get_scheduler(SCHED_KEY)
    ho_ids = {OWNER, *[str(x) for x in (cfg.get("recipient_employee_ids") or [])], *(await get_doc_settings())["team_ids"]}
    roles = [str(r).lower() for r in (cfg.get("recipient_roles") or []) if r]
    if roles:
        ho_ids |= {u["employee_id"] async for u in db.users.find({"role": {"$in": roles}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
    per: Dict[str, set] = {e: {"*"} for e in ho_ids}
    for s in {i["store"] for i in items}:
        for eid in await branch_directors(s):
            per.setdefault(str(eid), set()).add(s)
    msgs = []
    for eid, scope in sorted(per.items()):
        mine = [i for i in items if "*" in scope or i["store"] in scope]
        if not mine:
            continue
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password": 0}) or {}
        if not u or u.get("is_active") is False or u.get("is_test_account"):
            continue
        mob, _ = _choose_otp_mobile(u)
        em = official_email(u)
        msgs.append({"employee_id": eid, "name": u.get("name"), "all_stores": "*" in scope, "count": len(mine), "items": mine,
                     "mobile": mob or None, "email": em if em and is_official_email(em) else None,
                     "first": (u.get("name") or "there").split()[0].title()})
    return {"today": today.isoformat(), "items": items, "messages": msgs, "channels": cfg.get("channels") or {"email": True, "whatsapp": True}, "enabled": bool(cfg.get("enabled", True))}


def _public(plan: dict) -> dict:
    return {**plan, "messages": [{k: v for k, v in m.items() if k not in ("items", "first")} | {"stores": sorted({i["store"] for i in m["items"]})} for m in plan["messages"]]}


async def fire(force: bool = False, by: str = "scheduler") -> dict:
    from helpers.notifications import create_notification
    from routes.email_service import send_email
    from routes.whatsapp_nexus import _safety_mode
    from routes.whatsapp_service import send_whatsapp_text
    today = _today()
    day = today.isoformat()
    if not force and await already_fired(FIRE_LOG, "day_key", day):
        return {"skipped": True, "reason": "already sent today"}
    plan = await build_plan(today)
    if not (force or plan["enabled"]):
        return {"skipped": True, "reason": "switched off in Email Settings"}
    if _safety_mode():
        return {"skipped": True, "reason": "preview pod — nothing sent", **_public(plan)}
    if not force and not await claim_fire(FIRE_LOG, "day_key", day):
        return {"skipped": True, "reason": "already claimed"}
    ch, results = plan["channels"], []
    for m in plan["messages"]:
        title = f"Store licence renewal{'s' if m['count'] > 1 else ''} — {m['count']}"
        r = {"employee_id": m["employee_id"], "bell": False, "whatsapp": False, "email": False}
        try:
            await create_notification(title, " | ".join(_line(i) for i in m["items"])[:900], "branch_doc_expiry", recipient_employee_id=m["employee_id"],
                                      reference_type="branch_docs", reference_id=day)
            r["bell"] = True
        except Exception as e:  # noqa: BLE001
            logger.warning("[branch-docs] bell to %s failed: %s", m["employee_id"], e)
        if ch.get("whatsapp", True) and m["mobile"]:
            for t in wa_texts(m["first"], m["items"]):
                try:
                    res = await send_whatsapp_text(m["mobile"], t, context={"module": "branch_docs", "kind": "branch_doc_expiry", "employee_id": m["employee_id"]})
                    r["whatsapp"] = r["whatsapp"] or bool(res.get("success"))
                except Exception as e:  # noqa: BLE001
                    logger.warning("[branch-docs] WhatsApp to %s failed: %s", m["employee_id"], e)
        if ch.get("email", True) and m["email"]:
            try:
                res = await send_email([m["email"]], f"{title} · Nishka", email_html(m["first"], m["items"]))
                r["email"] = bool(res.get("success"))
                await log_send(scheduler_key=SCHED_KEY, status="ok" if r["email"] else "failed", recipient=m["email"], subject=title, error=str(res.get("error") or ""))
            except Exception as e:  # noqa: BLE001
                logger.warning("[branch-docs] e-mail to %s failed: %s", m["email"], e)
        results.append(r)
    reached = any(r["whatsapp"] or r["email"] for r in results)
    now = datetime.now(timezone.utc).isoformat()
    if reached:  # a milestone is used up only once someone was actually reached
        for i in plan["items"]:
            await db[ALERT_LOG].update_one({"key": i["key"]}, {"$setOnInsert": {**i, "sent_at": now, "by": by}}, upsert=True)
    if not force:
        await record_fire_result(FIRE_LOG, "day_key", day, [r["employee_id"] for r in results], reached, "" if reached or not plan["items"] else "nobody reached")
    return {"sent": reached, "results": results, **_public(plan)}


@router.get("/my-due")
async def my_due(request: Request):
    """pt.502 — Home card: store documents expiring within 60 days (or already expired) for the stores this person is reminded about
    (007 / renewal team / Email-Settings recipients / HR & leadership → every store; a store director → their stores)."""
    from routes.sales_dashboard.targets import branch_directors
    actor = getattr(request.state, "auth_user", None) or {}
    eid = str(actor.get("employee_id") or "")
    cfg = await get_scheduler(SCHED_KEY)
    roles = {str(r).lower() for r in (cfg.get("recipient_roles") or []) if r}
    every = eid in {OWNER, *[str(x) for x in (cfg.get("recipient_employee_ids") or [])], *(await get_doc_settings())["team_ids"]} or _is_admin(actor) or (actor.get("role") or "").lower() in roles
    today, items = _today(), []
    for m in await _stores():
        v = _view(m, today)
        due = [(k, d) for k, d in v["docs"].items() if d["days_left"] is not None and d["days_left"] <= LEAD_DAYS]
        if not due or not (every or eid in [str(x) for x in await branch_directors(v["name"])]):
            continue
        items += [{"store": v["name"], "branch_id": v["branch_id"], "kind": k, "label": d["label"], "number": d["number"], "expiry_date": d["expiry_date"],
                   "days_left": d["days_left"], "submitted": d["submitted"]} for k, d in due]
    return {"items": sorted(items, key=lambda i: (i["days_left"], i["store"])), "all_stores": every, "stages": list(STAGES[:-1])}


@router.get("/alerts/preview")
async def alerts_preview(request: Request):
    _require_admin(request)
    return _public(await build_plan(_today()))


@router.post("/alerts/run")
async def alerts_run(request: Request):
    actor = _require_admin(request)
    return await fire(force=True, by=str(actor.get("employee_id") or "admin"))


async def _loop():
    while True:
        try:
            cfg = await get_scheduler(SCHED_KEY)
            if cfg and cfg.get("enabled", True):
                now = datetime.now(timezone.utc) + timedelta(hours=4)
                hh, mm = map(int, (cfg.get("fire_time_uae") or "09:00").split(":"))
                if now.weekday() in (cfg.get("days_of_week") or range(7)) and (now.hour, now.minute) >= (hh, mm):
                    await fire()
        except Exception as e:  # noqa: BLE001
            logger.error("[branch-docs] loop error: %s", e)
        await asyncio.sleep(120)


def start_branch_doc_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
