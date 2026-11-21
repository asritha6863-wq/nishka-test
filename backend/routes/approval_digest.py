"""pt.521 — one morning WhatsApp per approver (10:00 UAE, Mon–Sat) listing everything still waiting for them: purchase requests at
their stage, every approval-engine item (PO / payment approvals, leave, rosters, travel, tickets, punch-ins) and approved supplier
payments still to pay (Accounts). Once per day (claimed in approval_digest_log, safe on several servers); QA items / QA people skipped."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.session_auth import actor_rank, current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Approvals"])
LOG = "approval_digest_log"
HOUR_UAE, LAST_HOUR_UAE = 10, 13   # sends from 10:00; catches up until 13:00 after a restart
MAX_ITEMS = 8
UAE = timedelta(hours=4)


def _days(since) -> str:
    try:
        d = (datetime.now(timezone.utc) - datetime.fromisoformat(str(since).replace("Z", "+00:00"))).days
    except (TypeError, ValueError):
        return ""
    return f" · {d}d waiting" if d >= 1 else ""


async def collect() -> dict:
    """{employee_id: [line, …]} — what is waiting for each person right now."""
    from routes import procurement_alerts as alerts
    from routes.approval_engine import _adapters
    from routes.procurement import PR_STAGES, _STEP_LABELS, get_settings
    from routes.procurement_payreq import payer_ids
    settings = await get_settings()
    tests = set(await db.users.distinct("employee_id", {"is_test_account": True}))
    out: dict = {}

    def add(eid: str, line: str) -> None:
        eid = str(eid or "")
        if eid and eid not in tests and line not in out.setdefault(eid, []):
            out[eid].append(line)

    async for pr in db.proc_requisitions.find({"status": {"$in": list(PR_STAGES)}}, {"_id": 0, "history": 0}):
        if str((pr.get("requested_by") or {}).get("employee_id") or "") in tests:
            continue
        line = (f"{pr.get('number')} {_STEP_LABELS.get(pr['status'], pr['status'])} · {pr.get('branch')} · {alerts._lines_brief(pr, 1)[:60]} · "
                f"{alerts.fx.pr_money(pr)}{_days(pr.get('stage_entered_at') or pr.get('submitted_at'))}")
        for p in await alerts.stage_approvers(pr["status"], settings, pr):
            add(p["employee_id"], line)
    ads = _adapters()
    async for r in db.approval_requests.find({"open": True}, {"_id": 0}):
        a = ads.get(r.get("kind"))
        item = await a.load(r["ref"], r.get("sub") or "") if a else None
        if not item or not await a.waiting(item, r.get("sub") or "", r["employee_id"]):
            continue
        if (await a.summary(item, r.get("sub") or "")).get("test"):
            continue
        add(r["employee_id"], f"{str(r.get('head') or a.label)[:90]}{_days(r.get('first_at'))}")
    pays = [x async for x in db.proc_payment_requests.find({"status": "approved"}, {"_id": 0, "number": 1, "supplier_name": 1, "amount": 1, "currency": 1, "po_number": 1, "approved_at": 1, "requested_by": 1})]
    for x in pays:
        if str((x.get("requested_by") or {}).get("employee_id") or "") in tests:
            continue
        for eid in payer_ids(settings):
            add(eid, f"Pay {x.get('number')} · {x.get('supplier_name')} · {alerts._money(x.get('amount'), x.get('currency'))} ({x.get('po_number')}){_days(x.get('approved_at'))}")
    return out


def message(first: str, lines: list) -> str:
    from routes.procurement_alerts import app_url
    shown = " · ".join(f"{i}) {ln}" for i, ln in enumerate(lines[:MAX_ITEMS], 1))
    more = f" · +{len(lines) - MAX_ITEMS} more" if len(lines) > MAX_ITEMS else ""
    return (f"☀️ Good morning {first} — {len(lines)} item{'s' if len(lines) != 1 else ''} waiting for your approval: {shown}{more} "
            f"| Please approve through the e-mail or open the portal: {app_url()}")


async def run_daily_digest(force: bool = False, dry_run: bool = False, only: Optional[list] = None) -> dict:
    from routes.approval_engine import _person
    from routes.procurement_alerts import _first
    from routes.whatsapp_service import send_whatsapp_text
    now_uae = datetime.now(timezone.utc) + UAE
    if not force and (now_uae.weekday() == 6 or not HOUR_UAE <= now_uae.hour < LAST_HOUR_UAE):
        return {"skipped": "Sunday / outside 10:00–13:00 UAE", "sent": 0}
    day = now_uae.date().isoformat()
    if not dry_run and not only:
        try:
            await db[LOG].insert_one({"day": day, "at": datetime.now(timezone.utc).isoformat(), "status": "running"})
        except Exception:  # noqa: BLE001 — duplicate key: another server (or an earlier tick) already sent today's digest
            return {"skipped": f"already sent for {day}", "sent": 0}
    rows, sent = [], 0
    for eid, lines in (await collect()).items():
        if only and eid not in only:
            continue
        p = await _person(eid)
        if not p or p.get("test"):
            continue
        text = message(_first(p.get("name") or "") or "there", lines)
        row = {"employee_id": eid, "name": p.get("name"), "items": len(lines), "text": text}
        if not dry_run:
            if p.get("mobile"):
                try:
                    r = await send_whatsapp_text(p["mobile"], text, context={"module": "routes.approval_digest", "kind": "approval_digest", "employee_id": eid})
                    row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
                except Exception as e:  # noqa: BLE001
                    row["whatsapp"] = f"failed: {e}"
                sent += row["whatsapp"] == "sent"
            else:
                row["whatsapp"] = "no mobile"
        rows.append(row)
    if not dry_run and not only:
        await db[LOG].update_one({"day": day}, {"$set": {"status": "done", "sent": sent, "recipients": [{k: v for k, v in r.items() if k != "text"} for r in rows]}})
    return {"day": day, "dry_run": dry_run, "sent": sent, "people": len(rows), "results": rows}


async def digest_loop() -> None:
    from routes import approval_speed_report as speed   # pt.572 — Monday 10:00 UAE weekly approval speed report
    await db[LOG].create_index("day", unique=True)
    await speed.ensure_index()
    logger.info("[approval-digest] morning approvals WhatsApp scheduler started (10:00 UAE, Mon–Sat)")
    while True:
        try:
            res = await run_daily_digest()
            if res.get("people"):
                logger.info("[approval-digest] %s: %s people, %s WhatsApp sent", res["day"], res["people"], res["sent"])
        except Exception as e:  # noqa: BLE001
            logger.error("[approval-digest] loop error: %s", e)
        try:
            sp = await speed.run_weekly()
            if sp.get("people"):
                logger.info("[approval-speed] week %s: report sent to %s people", sp["week"], sp["people"])
        except Exception as e:  # noqa: BLE001
            logger.error("[approval-speed] loop error: %s", e)
        await asyncio.sleep(300)


@router.post("/approvals/daily-digest/run")
async def run_digest_now(request: Request, dry_run: bool = True, employee_id: Optional[str] = None):
    """Admin: preview (default) or send the morning digest now — employee_id limits it to one person."""
    actor = current_actor(request) or {}
    if actor_rank(actor) < 1000:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_daily_digest(force=True, dry_run=dry_run, only=[employee_id] if employee_id else None)
