"""
pt.271 — Two Monday WhatsApp schedulers driven from the Email Settings registry:

  • overstock_alerts        — each ACTIVE branch's Director (Masters → Branches)
                              gets the branch's 3 most overstocked categories
                              (weight GAP % vs proposal, last 30 days); every COO
                              gets one chain-wide summary.
  • template_drift_reminder — weekly reminder (WhatsApp + email) that the combined
                              Walk-In WhatsApp template still lacks the active
                              stores; auto-stops the week the new template is adopted.

Both are self-guarded (enabled · due · once per ISO week) and are ticked every
minute from the Daily Sales scheduler loop.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.email_settings import get_scheduler, log_send, normalize_phone_intl

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/overstock-alerts", tags=["Overstock Alerts"])

UAE_OFFSET = timedelta(hours=4)
OVERSTOCK_KEY = "overstock_alerts"
OVERSTOCK_LOG = "overstock_alerts_log"
REMINDER_KEY = "template_drift_reminder"
REMINDER_LOG = "template_reminder_log"


def _now_uae() -> datetime:
    return datetime.now(timezone.utc) + UAE_OFFSET


def _week_key(now: datetime) -> str:
    y, w, _ = now.isocalendar()
    return f"{y}-W{w:02d}"


def _due(cfg: dict, now: datetime, default_time: str) -> bool:
    days = cfg.get("days_of_week")
    if days is not None and now.weekday() not in days:
        return False
    try:
        hh, mm = (cfg.get("fire_time_uae") or default_time).split(":")
        return (now.hour, now.minute) >= (int(hh), int(mm))
    except Exception:
        return False


def _ddmmyyyy(iso: str) -> str:
    try:
        return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return iso


async def _users_by_ids(ids: list) -> list:
    proj = {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1, "work_email": 1, "email": 1, "role": 1}
    out = []
    if not ids:
        return out
    async for u in db.users.find({"employee_id": {"$in": [str(i) for i in ids]}}, proj):
        em = (u.get("work_email") or u.get("email") or "").strip() or None
        out.append({"employee_id": u.get("employee_id"), "name": u.get("name"), "role": u.get("role"),
                    "mobile": normalize_phone_intl(u.get("mobile_number")), "email": em if (em and "@" in em) else None})
    return out


async def _users_by_role(role: str) -> list:
    proj = {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1, "work_email": 1, "email": 1, "role": 1}
    out = []
    async for u in db.users.find({"role": role, "is_active": {"$ne": False}, "employment_status": {"$nin": ["RESIGNED", "TERMINATED"]}}, proj):
        em = (u.get("work_email") or u.get("email") or "").strip() or None
        out.append({"employee_id": u.get("employee_id"), "name": u.get("name"), "role": u.get("role"),
                    "mobile": normalize_phone_intl(u.get("mobile_number")), "email": em if (em and "@" in em) else None})
    return out


def _short(name: str) -> str:
    parts = str(name or "").split()
    return " ".join(parts[:2]).title() if parts else "there"


def _fmt_w(v: float, unit: str) -> str:
    return f"{v:,.0f} {unit}" if unit != "ct" or v >= 100 else f"{v:,.1f} {unit}"


# ─────────────────────────────────────────────────────────────────────────────
# Overstock alerts
# ─────────────────────────────────────────────────────────────────────────────
async def build_overstock_alerts(window_days: int = 30, top_n: int = 3, threshold: float = -5.0) -> dict:
    """Per-branch top-N overstocked categories (GAP % = (proposal − avg) ÷ proposal,
    weight basis) + a chain-wide summary. Uses the cached Stock Turn report."""
    from routes.sales_dashboard.stock_turn import get_stock_turn_report
    today = _now_uae().date()
    d_from = (today - timedelta(days=window_days - 1)).isoformat()
    d_to = today.isoformat()
    data = await get_stock_turn_report(employee_id="superadmin", from_date=d_from, to_date=d_to, branch=None, category=None, refresh=False)

    active_branches = {}
    async for b in db.branches.find({}, {"_id": 0, "name": 1, "director_id": 1, "manager_id": 1, "status": 1}):
        active_branches[str(b.get("name") or "").upper()] = b
    director_ids = {str(b.get("director_id")).strip() for b in active_branches.values() if b.get("director_id")}
    directors = {u["employee_id"]: u for u in await _users_by_ids(sorted(director_ids))}

    period = f"{_ddmmyyyy(d_from)} → {_ddmmyyyy(d_to)}"
    branches_out, chain_rows = [], []
    for br in data.get("branches", []):
        name = str(br.get("branch") or "").upper()
        meta = active_branches.get(name)
        if not meta or str(meta.get("status") or "active").lower() != "active" or name == "HO":
            continue
        rows = []
        for c in br.get("categories", []):
            prop = float(c.get("proposal_stock_wt") or 0)
            avg = float(c.get("avg_stock_wt") or 0)
            if prop <= 0:
                continue
            gap = (prop - avg) / prop * 100.0
            if gap <= threshold:
                rows.append({"category": c["category"], "gap": round(gap, 1), "avg": avg, "proposal": prop,
                             "unit": c.get("unit") or "g", "excess": avg - prop})
        rows.sort(key=lambda r: r["gap"])
        top = rows[:top_n]
        did = str(meta.get("director_id") or "").strip()
        director = directors.get(did)
        lines = [f"{i + 1}. {r['category'].title()} — over by {abs(r['gap']):.0f}% (avg {_fmt_w(r['avg'], r['unit'])} vs proposal {_fmt_w(r['proposal'], r['unit'])})" for i, r in enumerate(top)]
        msg = (f"📦 Nishka Overstock check · {name} · {period}\n"
               f"Most overstocked vs proposal (weight):\n" + "\n".join(lines) +
               "\nPlease review the mix — Nishka One → Stock Turn → Heatmap.") if top else None
        branches_out.append({"branch": name, "director_id": did or None, "director": director.get("name") if director else None,
                             "director_phone_masked": (director.get("mobile")[:-4] + "XXXX") if director and director.get("mobile") else None,
                             "has_director": bool(director and director.get("mobile")), "top": top, "message": msg, "skip": not top})
        for r in top:
            chain_rows.append({"branch": name, **r})
    chain_rows.sort(key=lambda r: r["gap"])
    by_branch = [f"{b['branch']}: " + ", ".join(f"{r['category'].title()} over by {abs(r['gap']):.0f}%" for r in b["top"]) for b in branches_out if b["top"]]
    summary = (f"📦 Nishka Overstock summary · all stores · {period}\n" + "\n".join(by_branch) +
               (f"\nChain-wide worst: " + "; ".join(f"{r['category'].title()} @ {r['branch']} over by {abs(r['gap']):.0f}%" for r in chain_rows[:3]) if chain_rows else "") +
               "\nDirectors have each received their store's list.") if by_branch else None
    return {"window_days": window_days, "period": period, "from_date": d_from, "to_date": d_to, "threshold": threshold, "top_n": top_n,
            "branches": branches_out, "summary": summary, "coo_recipients": await _users_by_role("coo"),
            "cache_meta": data.get("cache_meta")}


async def _run_overstock_alerts(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    cfg = await get_scheduler(OVERSTOCK_KEY)
    now = _now_uae()
    wk = _week_key(now)
    log = await db[OVERSTOCK_LOG].find_one({"week_key": wk}, {"_id": 0}) or {}
    if not force:
        if not cfg.get("enabled", False):
            return {"skipped": True, "reason": "disabled"}
        if log.get("done"):
            return {"skipped": True, "reason": "already ran this week"}
        if not _due(cfg, now, "09:30"):
            return {"skipped": True, "reason": "not due"}
    if not (cfg.get("channels") or {}).get("whatsapp", True):
        return {"skipped": True, "reason": "whatsapp_off"}
    built = await build_overstock_alerts(int(cfg.get("window_days") or 30), int(cfg.get("top_n") or 3), float(cfg.get("threshold_gap") or -5))
    if dry_run:
        return {"dry_run": True, **built}
    from routes.whatsapp_service import send_whatsapp_text
    results = []
    for b in built["branches"]:
        if not b["message"]:
            results.append({"branch": b["branch"], "skipped": "nothing overstocked"})
            continue
        director = next((u for u in await _users_by_ids([b["director_id"]]) if u.get("mobile")), None) if b.get("director_id") else None
        if not director:
            results.append({"branch": b["branch"], "skipped": "no director with a mobile number"})
            continue
        try:
            res = await send_whatsapp_text(director["mobile"], b["message"])
        except Exception as e:
            res = {"success": False, "error": str(e)}
        ok, sup = bool(res.get("success")), bool(res.get("suppressed"))
        results.append({"branch": b["branch"], "to": director.get("name"), "employee_id": director.get("employee_id"), "success": ok, "suppressed": sup,
                        "error": None if (ok or sup) else (res.get("error") or res.get("reason") or "send failed")})
        await log_send(scheduler_key=OVERSTOCK_KEY, status="ok" if (ok or sup) else "failed", recipient=director["mobile"],
                       subject=f"Overstock alert · {b['branch']}", error="" if (ok or sup) else (res.get("error") or "send failed"))
    coo_results = []
    if built["summary"] and cfg.get("coo_summary", True):
        for u in built["coo_recipients"]:
            if not u.get("mobile"):
                continue
            try:
                res = await send_whatsapp_text(u["mobile"], built["summary"])
            except Exception as e:
                res = {"success": False, "error": str(e)}
            ok, sup = bool(res.get("success")), bool(res.get("suppressed"))
            coo_results.append({"to": u.get("name"), "employee_id": u.get("employee_id"), "success": ok, "suppressed": sup,
                                "error": None if (ok or sup) else (res.get("error") or "send failed")})
            await log_send(scheduler_key=OVERSTOCK_KEY, status="ok" if (ok or sup) else "failed", recipient=u["mobile"],
                           subject="Overstock summary · all stores", error="" if (ok or sup) else (res.get("error") or "send failed"))
    sent = sum(1 for r in results if r.get("success") or r.get("suppressed")) + sum(1 for r in coo_results if r["success"] or r["suppressed"])
    await db[OVERSTOCK_LOG].update_one(
        {"week_key": wk},
        {"$set": {"week_key": wk, "ran_at": now.isoformat(), "period": built["period"],
                  **({"done": True} if not force else {"manual_by": requested_by, "manual_at": now.isoformat()}),
                  "results": results, "coo_results": coo_results, "sent": sent}},
        upsert=True)
    return {"sent": sent, "results": results, "coo_results": coo_results, "period": built["period"],
            "suppressed": any(r.get("suppressed") for r in results + coo_results)}


class RunBody(BaseModel):
    dry_run: Optional[bool] = False


def _leadership(request: Request) -> dict:
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    role = (actor.get("role") or "").lower() if actor else ""
    if not actor or (actor_rank(actor) < 1000 and role not in ("coo", "chairman", "md")):
        raise HTTPException(403, "Leadership only.")
    return actor


@router.get("/preview")
async def overstock_preview(request: Request):
    _leadership(request)
    cfg = await get_scheduler(OVERSTOCK_KEY)
    built = await build_overstock_alerts(int(cfg.get("window_days") or 30), int(cfg.get("top_n") or 3), float(cfg.get("threshold_gap") or -5))
    wk = _week_key(_now_uae())
    built["this_week"] = await db[OVERSTOCK_LOG].find_one({"week_key": wk}, {"_id": 0})
    built["enabled"] = bool(cfg.get("enabled", False))
    built["fire_time_uae"] = cfg.get("fire_time_uae") or "09:30"
    built["coo_recipients"] = [{"employee_id": u["employee_id"], "name": u["name"], "has_mobile": bool(u.get("mobile"))} for u in built["coo_recipients"]]
    return built


@router.post("/run-now")
async def overstock_run_now(request: Request, body: RunBody | None = None):
    actor = _leadership(request)
    out = await _run_overstock_alerts(force=True, dry_run=bool(body and body.dry_run), requested_by=actor.get("employee_id") or "")
    if out.get("dry_run"):
        out["coo_recipients"] = [{"employee_id": u["employee_id"], "name": u["name"], "has_mobile": bool(u.get("mobile"))} for u in out["coo_recipients"]]
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Six-store template reminder
# ─────────────────────────────────────────────────────────────────────────────
async def build_template_reminder() -> dict:
    from routes.walk_in_summary import combined_template_status
    st = await combined_template_status()
    if not st.get("has_drift"):
        return {"resolved": True, "status": st, "message": None, "subject": None}
    waba = st.get("waba") or {}
    n = len(st.get("recommended_stores") or [])
    if waba.get("ready"):
        state, headline = "ready", f"✅ '{waba['ready'][0]}' is APPROVED with {st['expected_param_count']} variables — open Nishka One → Walk-In Tracker → Settings → Fix it → Adopt. The nightly report then covers all {n} stores."
    elif waba.get("pending"):
        state, headline = "pending", f"⏳ '{waba['pending'][0]}' is waiting for Meta approval — check again in ConnectPanels; once approved, press Adopt in Walk-In settings."
    else:
        state, headline = "missing", (f"⚠ The combined Walk-In WhatsApp report still covers {len(st['current'].get('stores') or [])} stores while {n} are active "
                                       f"({', '.join(st.get('recommended_stores') or [])}). Create '{st['suggested_name']}' ({st['expected_param_count']} variables, en_US, Utility) in ConnectPanels — "
                                       "the exact body text is in Nishka One → Walk-In Tracker → Settings → Fix it.")
    msg = f"🔔 Nishka One weekly reminder · six-store WhatsApp template\n{headline}\nThis reminder stops automatically once the new template is adopted."
    subject = {"ready": "✅ Six-store WhatsApp template approved — adopt it", "pending": "⏳ Six-store WhatsApp template awaiting Meta approval",
               "missing": "⚠ Reminder: create the six-store WhatsApp template"}[state]
    html = ("<div style='font-family:Arial,sans-serif;color:#1F2937;font-size:14px;line-height:1.55'>"
            f"<h3 style='margin:0 0 8px'>{subject}</h3><p>{headline}</p>"
            "<p style='color:#6B7280;font-size:12px'>Steps:</p><ol style='color:#374151;font-size:13px'>" +
            "".join(f"<li>{s}</li>" for s in (st.get("steps") or [])) + "</ol>"
            "<p style='color:#6B7280;font-size:12px'>Template body to paste (exact):</p>"
            f"<pre style='background:#F8FAFC;border:1px solid #E2E8F0;border-radius:6px;padding:10px;font-size:12px;white-space:pre-wrap'>{st.get('body_text','')}</pre>"
            "<p style='color:#9CA3AF;font-size:11px'>This weekly reminder stops automatically once the new template is adopted in Walk-In settings.</p></div>")
    return {"resolved": False, "state": state, "message": msg, "subject": subject, "html": html, "status": {k: st.get(k) for k in ("current", "recommended_stores", "expected_param_count", "suggested_name")}, "waba": waba}


async def _reminder_recipients(cfg: dict) -> list:
    ids = [str(x).strip() for x in (cfg.get("reminder_ids") or ["107"]) if str(x).strip()]
    out = {u["employee_id"]: u for u in await _users_by_ids(ids)}
    for role in (cfg.get("reminder_roles") or ["coo"]):
        for u in await _users_by_role(str(role).lower()):
            out.setdefault(u["employee_id"], u)
    return list(out.values())


async def _run_template_reminder(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    cfg = await get_scheduler(REMINDER_KEY)
    now = _now_uae()
    wk = _week_key(now)
    log = await db[REMINDER_LOG].find_one({"week_key": wk}, {"_id": 0}) or {}
    if not force:
        if not cfg.get("enabled", True):
            return {"skipped": True, "reason": "disabled"}
        if log.get("done"):
            return {"skipped": True, "reason": "already ran this week"}
        if not _due(cfg, now, "10:00"):
            return {"skipped": True, "reason": "not due"}
    built = await build_template_reminder()
    recips = await _reminder_recipients(cfg)
    if built.get("resolved"):
        if not force:
            await db[REMINDER_LOG].update_one({"week_key": wk}, {"$set": {"week_key": wk, "done": True, "ran_at": now.isoformat(), "resolved": True}}, upsert=True)
        return {"skipped": True, "reason": "resolved", "note": "The combined template already covers every active store — nothing to remind. 🎉",
                "recipients": [{"employee_id": u["employee_id"], "name": u["name"]} for u in recips]}
    if dry_run:
        return {"dry_run": True, **{k: built[k] for k in ("state", "message", "subject", "status", "waba")},
                "recipients": [{"employee_id": u["employee_id"], "name": u["name"], "has_mobile": bool(u.get("mobile")), "email": u.get("email")} for u in recips]}
    channels = cfg.get("channels") or {"email": True, "whatsapp": True}
    from routes.whatsapp_service import send_whatsapp_text
    results = []
    for u in recips:
        entry = {"employee_id": u["employee_id"], "name": u["name"], "whatsapp": None, "email": None}
        if channels.get("whatsapp", True) and u.get("mobile"):
            try:
                res = await send_whatsapp_text(u["mobile"], built["message"])
            except Exception as e:
                res = {"success": False, "error": str(e)}
            entry["whatsapp"] = "suppressed" if res.get("suppressed") else ("ok" if res.get("success") else (res.get("error") or res.get("reason") or "failed"))
            await log_send(scheduler_key=REMINDER_KEY, status="ok" if (res.get("success") or res.get("suppressed")) else "failed",
                           recipient=u["mobile"], subject=built["subject"], error="" if (res.get("success") or res.get("suppressed")) else str(res.get("error") or "failed"))
        if channels.get("email", True) and u.get("email"):
            try:
                from routes.email_service import send_email
                r = await send_email([u["email"]], built["subject"], built["html"])
                entry["email"] = "ok" if r.get("success") else (r.get("error") or "failed")
            except Exception as e:
                entry["email"] = str(e)[:120]
            await log_send(scheduler_key=REMINDER_KEY, status="ok" if entry["email"] == "ok" else "failed", recipient=u["email"],
                           subject=built["subject"], error="" if entry["email"] == "ok" else str(entry["email"]))
        results.append(entry)
    await db[REMINDER_LOG].update_one(
        {"week_key": wk},
        {"$set": {"week_key": wk, "ran_at": now.isoformat(), "state": built["state"], "results": results,
                  **({"done": True} if not force else {"manual_by": requested_by, "manual_at": now.isoformat()})}},
        upsert=True)
    return {"state": built["state"], "message": built["message"], "results": results}


reminder_router = APIRouter(prefix="/api/walk-ins/daily-summary/template-reminder", tags=["Walk-In Daily Summary"])


@reminder_router.post("/run-now")
async def template_reminder_run_now(request: Request, body: RunBody | None = None):
    actor = _leadership(request)
    return await _run_template_reminder(force=True, dry_run=bool(body and body.dry_run), requested_by=actor.get("employee_id") or "")


@reminder_router.get("/status")
async def template_reminder_status(request: Request):
    _leadership(request)
    cfg = await get_scheduler(REMINDER_KEY)
    wk = _week_key(_now_uae())
    return {"enabled": bool(cfg.get("enabled", True)), "fire_time_uae": cfg.get("fire_time_uae") or "10:00",
            "recipients": [{"employee_id": u["employee_id"], "name": u["name"]} for u in await _reminder_recipients(cfg)],
            "this_week": await db[REMINDER_LOG].find_one({"week_key": wk}, {"_id": 0})}


async def tick_monday_schedulers():
    """Called every minute from the Daily Sales loop."""
    try:
        await _run_overstock_alerts(force=False)
    except Exception as e:
        logger.error(f"[overstock-alerts] {e}")
    try:
        await _run_template_reminder(force=False)
    except Exception as e:
        logger.error(f"[template-reminder] {e}")
