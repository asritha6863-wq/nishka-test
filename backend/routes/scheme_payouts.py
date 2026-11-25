"""pt.381 — Scheme incentive policy (editable), weekly Monday payout runs with staged clawbacks,
scheme-customer CRM list and customer instalment nudges.

Policy (user, 19/10/2026): incentive = rate % of the FIRST monthly instalment, paid in the Monday
payout after enrolment. Every report upload re-evaluates each customer:
  • < 3 instalments and (withdrawn / closed / not paid for 3 consecutive months) → 100 % clawback
  • 3–5 instalments and (settled before 6 / stopped paying)                        → 50 % clawback
  • ≥ 6 instalments paid                                                          → locked, never deducted
Clawbacks are deducted from the seller's next Monday payout (negative balance carries forward)."""
from __future__ import annotations

import hmac
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import APIRouter, BackgroundTasks, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pymongo import UpdateOne

from database import db
from helpers.branch_scope import get_user_allowed_branches, normalize_branch
from helpers.email_settings import normalize_phone_intl, official_email
from helpers.permissions import verify_permission
from helpers.notifications import create_bulk_notifications
from helpers.session_auth import current_actor
from routes.scheme_targets import BATCHES, COL, UPLOAD_ROLES, _ddmm, _is_management, _today_uae, my_payout_line, overdue_rows

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Scheme Payouts"])
cron_router = APIRouter(prefix="/api/cron", tags=["Cron"])

RUNS = "scheme_payout_runs"
PAYMENTS = "scheme_incentive_payments"
NUDGE_LOG = "scheme_customer_nudge_log"
POLICY_KEY = "scheme_incentive_policy"
HO_ROLES = {"superadmin", "hr", "coo", "chairman", "md", "admin", "ceo", "accounts", "finance"}
# POS statuses: Pending = enrolled, nothing paid · Active = paying · Overdue = instalment missed · Fund Transfer = closed, money
# used for a purchase · Fund Withdraw = closed, money refunded · Completed = all instalments paid
ENDED = {"FUND WITHDRAW", "FUND TRANSFER", "WITHDRAWN", "CLOSED", "CANCELLED", "CANCELED", "REJECTED"}
COMPLETED = {"MATURED", "REDEEMED", "COMPLETED", "SETTLED"}
PAYING = {"ACTIVE", "RUNNING", "LIVE", "OVERDUE"}
# projection for payout / CRM reads — the full POS row is ~1.2 KB and 4,000+ rows otherwise take ~1 min on a slow DB link
LEAN = {"_id": 0, "invoice_number": 1, "customer_name": 1, "mobile": 1, "scheme_type": 1, "redemption_on": 1, "first_installment_amount": 1, "installments_paid": 1,
        "installments_total": 1, "paid_amount": 1, "balance_amount": 1, "invoice_date": 1, "maturity_date": 1, "next_payment_date": 1, "last_installment_date": 1,
        "pos_status": 1, "scheme_status": 1, "store_branch": 1, "employee_name": 1, "employee_id": 1, "sales_person_raw": 1, "incentive": 1, "paid_history": 1, "crm": 1, "followup": 1, "seller_assigned": 1, "part_review": 1}
DIRECT_LABEL = "Direct — no salesperson"  # pt.458 — mirrored in routes/scheme_crm.py

POLICY_DEFAULT = {
    "rate_pct": 5.0,
    "base": "first_installment",
    "min_installment": 100.0,
    "full_clawback_below_installments": 3,
    "half_clawback_below_installments": 6,
    "half_clawback_pct": 50.0,
    "lapse_months": 3,
    "incentive_start_date": "2026-10-19",  # schemes joined before this were paid outside the system (clawbacks still apply)
    "historic_clawbacks": False,  # False = schemes that had ALREADY stopped/closed before the system started are not deducted
    "auto_generate": True,
    "notify_sellers_on_pay": True,
    "customer_nudge_enabled": False,
    "customer_nudge_days_before": 1,
    "customer_nudge_template": "Dear {customer}, a gentle reminder from Nishka Jewellery: your {scheme} instalment of AED {amount} is due on {due}. Please visit our {branch} showroom or contact your advisor {seller}. Thank you for saving with us!",
    "overdue_sheet_enabled": True,  # Monday 08:15 — e-mail each store its overdue scheme customers by seller
    "overdue_sheet_emails": {},  # {branch: "a@nishka…, b@nishka…"} on top of the store's manager / director official e-mails
    # pt.385 — automated WhatsApp to customers 1–2 months overdue (OFF until switched on), store contacts, streak bonus
    "overdue_nudge_enabled": False,
    "overdue_nudge_from_days": 3,
    "overdue_nudge_max_months": 2,
    "overdue_nudge_every_days": 14,
    "overdue_nudge_daily_cap": 150,  # oldest overdue first; the rest go out on the following days
    "overdue_nudge_template": "Dear {customer}, a gentle reminder from Nishka Jewellery {branch}: your {scheme} instalment of AED {amount} due on {due} is still pending ({months} month(s), AED {amount_due} in total). Please visit the showroom or call {store_phone} to continue your scheme and keep your benefits. Thank you!",
    "store_contacts": {},  # {branch: "+971 4 …"} used as {store_phone} in customer messages
    "streak_bonus_aed": 10.0,  # bonus on the Monday sheet for every customer who reaches 6 on-time payments after the system start (0 = off)
}


def _now():
    return datetime.now(timezone.utc)


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def _d(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


async def load_policy() -> dict:
    doc = await db.settings.find_one({"setting_type": POLICY_KEY}, {"_id": 0}) or {}
    pol = {**POLICY_DEFAULT, **{k: v for k, v in (doc.get("policy") or {}).items() if k in POLICY_DEFAULT}}
    pol["updated_at"] = doc.get("updated_at")
    pol["updated_by"] = doc.get("updated_by")
    return pol


@router.get("/scheme-policy")
async def get_policy(request: Request):
    pol = await load_policy()
    pol["known_branches"] = sorted(b for b in await db[COL].distinct("store_branch", {"source": "pos_report"}) if b)
    last = await db.settings.find_one({"setting_type": "scheme_overdue_sheet_last_run"}, {"_id": 0, "run": 1})
    pol["overdue_sheet_last_run"] = (last or {}).get("run")
    return pol


@router.put("/scheme-policy")
async def put_policy(request: Request, body: dict = Body(...)):
    me = current_actor(request)
    if not (me and ((me.get("role") or "").lower() in {"superadmin", "hr", "coo", "chairman", "md"} or me.get("is_admin") is True)):
        raise HTTPException(status_code=403, detail="Only HR / head office can change the scheme policy")
    cur = await load_policy()
    upd: Dict[str, object] = {}
    for k, default in POLICY_DEFAULT.items():
        if k not in body:
            continue
        v = body[k]
        if isinstance(default, bool):
            upd[k] = bool(v)
        elif isinstance(default, dict):
            upd[k] = {normalize_branch(str(b)): str(e or "").strip() for b, e in (v or {}).items() if str(b).strip() and str(e or "").strip()} if isinstance(v, dict) else {}
        elif isinstance(default, (int, float)) and not isinstance(default, bool):
            try:
                upd[k] = int(v) if isinstance(default, int) else float(v)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"{k} must be a number")
        else:
            upd[k] = str(v or "").strip()
    if upd.get("rate_pct", cur["rate_pct"]) <= 0 or upd.get("rate_pct", cur["rate_pct"]) > 100:
        raise HTTPException(status_code=400, detail="Rate must be between 0 and 100 %")
    if upd.get("incentive_start_date") and not _d(upd["incentive_start_date"]):
        raise HTTPException(status_code=400, detail="Start date must be YYYY-MM-DD")
    pol = {**{k: cur[k] for k in POLICY_DEFAULT}, **upd}
    await db.settings.update_one({"setting_type": POLICY_KEY}, {"$set": {"setting_type": POLICY_KEY, "policy": pol, "updated_at": _now().isoformat(), "updated_by": me.get("employee_id")}}, upsert=True)
    await db.scheme_policy_audit.insert_one({"at": _now(), "by": me.get("employee_id"), "changes": {k: {"from": cur.get(k), "to": v} for k, v in upd.items() if cur.get(k) != v}})
    if any(cur.get(k) != pol.get(k) for k in ("lapse_months", "full_clawback_below_installments", "half_clawback_below_installments")):
        from routes.scheme_crm import refresh_crm
        await refresh_crm(pol)
    return await get_policy(request)


# ───────────────────────────── evaluation ─────────────────────────────
def evaluate(doc: dict, pol: dict, today: Optional[date] = None) -> dict:
    """Incentive amount + the clawback % the policy demands RIGHT NOW for one scheme."""
    today = today or _today_uae()
    paid_n = int(doc.get("installments_paid") or 0)
    status = (doc.get("pos_status") or doc.get("scheme_status") or "").strip().upper()
    first = float(doc.get("first_installment_amount") or 0)
    ended = status in ENDED or (doc.get("scheme_status") == "Closed")
    completed = status in COMPLETED or (doc.get("scheme_status") == "Completed")
    nxt = _d(doc.get("next_payment_date"))
    days_overdue = (today - nxt).days if nxt and nxt < today else 0
    lapsed = days_overdue >= int(pol["lapse_months"]) * 30
    amount = round(first * float(pol["rate_pct"]) / 100, 2) if first >= float(pol["min_installment"]) else 0.0
    eligible = status in PAYING or completed
    eligible = eligible and paid_n >= 1 and amount > 0
    full_below, half_below = int(pol["full_clawback_below_installments"]), int(pol["half_clawback_below_installments"])
    if paid_n >= half_below:
        pct, reason, stage = 0.0, "", "locked"
    elif ended or lapsed or (completed and paid_n < half_below):
        why = ("fund transferred" if status == "FUND TRANSFER" else "withdrawn / closed") if ended else "settled early" if completed else f"no payment for {int(pol['lapse_months'])} months"
        if paid_n < full_below:
            pct, reason, stage = 100.0, f"{why} with {paid_n} instalment{'s' if paid_n != 1 else ''} paid (< {full_below})", "clawback_full"
        else:
            pct, reason, stage = float(pol["half_clawback_pct"]), f"{why} with {paid_n} instalments paid (< {half_below})", "clawback_half"
    else:
        pct, reason, stage = 0.0, "", "running"
    return {"amount": amount, "eligible": eligible, "clawback_pct": pct, "reason": reason, "stage": stage, "paid_n": paid_n,
            "days_overdue": days_overdue, "lapsed": lapsed, "ended": ended, "completed": completed}


def _paid_so_far(doc: dict, pol: Optional[dict] = None) -> dict:
    inc = doc.get("incentive") or {}
    cbs = inc.get("clawbacks") or []
    if (pol or {}).get("historic_clawbacks"):
        cbs = [c for c in cbs if not c.get("baseline")]
    return {"paid": bool(inc.get("paid_run_id") or inc.get("paid_externally")), "amount": float(inc.get("amount") or 0),
            "clawback_pct": float(sum(float(c.get("pct") or 0) for c in cbs)), "inc": inc}


# ───────────────────────────── weekly run ─────────────────────────────
async def _revert_run(run: dict):
    """Undo an unpaid sheet so it can be regenerated. 'Paid before system' marks + their baselines are kept — they are not sheet-specific."""
    rid = run["run_id"]
    await db[COL].update_many({"incentive.paid_run_id": rid}, {"$unset": {"incentive.paid_run_id": "", "incentive.paid_week": ""}})
    await db[COL].update_many({"incentive.streak_bonus_run_id": rid}, {"$unset": {"incentive.streak_bonus_run_id": "", "incentive.streak_bonus": ""}})
    await db[COL].update_many({"incentive.clawbacks.run_id": rid}, {"$pull": {"incentive.clawbacks": {"run_id": rid}}})
    await db[RUNS].delete_one({"run_id": rid})


async def generate_run(week_start: date, by: str) -> dict:
    week_end = week_start + timedelta(days=6)
    payout_date = week_start + timedelta(days=7)
    existing = await db[RUNS].find_one({"week_start": _iso(week_start)}, {"_id": 0})
    if existing and existing.get("status") in ("paid", "partial"):
        raise HTTPException(status_code=409, detail=f"The sheet for week {_ddmm(_iso(week_start))}–{_ddmm(_iso(week_end))} is already {existing['status']} — it cannot be regenerated")
    if existing:
        await _revert_run(existing)
    pol = await load_policy()
    start_cut = _d(pol["incentive_start_date"]) or week_start
    today = _today_uae()
    run_id = str(uuid.uuid4())
    half_below = int(pol["half_clawback_below_installments"])
    bonus_aed = float(pol.get("streak_bonus_aed") or 0)
    # only schemes that can still matter: payable/markable now, paid by a sheet, marked paid-before-system and not yet locked, or a fresh 6-payment streak
    q = {"source": "pos_report", "$or": [
        {"pos_status": {"$regex": "^(" + "|".join(s.lower() for s in PAYING | COMPLETED) + ")$", "$options": "i"}, "incentive.paid_externally": {"$ne": True}, "incentive.paid_run_id": {"$exists": False}},
        {"incentive.paid_run_id": {"$exists": True}},
        {"incentive.paid_externally": True, "installments_paid": {"$lt": half_below}},
        {"paid_history.0": {"$exists": True}, "installments_paid": {"$gte": half_below}, "incentive.streak_bonus_run_id": {"$exists": False}},
    ]}
    docs = await db[COL].find(q, LEAN).to_list(None)
    lines: Dict[str, dict] = {}

    def line_for(doc: dict) -> dict:
        key = doc.get("employee_id") or f"name:{doc.get('employee_name') or doc.get('sales_person_raw') or '—'}"
        ln = lines.get(key)
        if not ln:
            ln = lines[key] = {"employee_id": doc.get("employee_id") or "", "name": doc.get("employee_name") or doc.get("sales_person_raw") or "—",
                               "branch": doc.get("store_branch") or "—", "unlinked": not doc.get("employee_id"), "new": [], "clawbacks": [], "bonuses": [],
                               "gross": 0.0, "bonus": 0.0, "deductions": 0.0, "carry_in": 0.0, "net": 0.0, "payable": 0.0, "carry_out": 0.0, "paid": False}
        return ln

    ext_marked = baselined = 0
    ops: list = []
    ext_groups: dict = {}  # (amount, baseline pct) → invoices: thousands of historic schemes are marked with a handful of update_many calls
    for doc in docs:
        ev = evaluate(doc, pol, today)
        inv = doc["invoice_number"]
        joined = _d(doc.get("invoice_date"))
        state = _paid_so_far(doc, pol)
        # 0) streak bonus — the customer crossed `half_below` on-time payments AFTER the system started (recorded by the importer), scheme still paying
        st_now = (doc.get("pos_status") or "").strip().upper()
        if (bonus_aed > 0 and ev["paid_n"] >= half_below and (st_now in PAYING - {"OVERDUE"} or ev["completed"]) and not state["inc"].get("streak_bonus_run_id")
                and any(int(h.get("from") or 0) < half_below <= int(h.get("to") or 0) for h in doc.get("paid_history") or [])):
            ln = line_for(doc)
            ln["bonuses"].append({"invoice_number": inv, "customer": doc.get("customer_name"), "scheme_type": doc.get("scheme_type"), "paid_n": ev["paid_n"], "amount": bonus_aed})
            ln["bonus"] = round(ln["bonus"] + bonus_aed, 2)
            ops.append(UpdateOne({"invoice_number": inv}, {"$set": {"incentive.streak_bonus_run_id": run_id, "incentive.streak_bonus": bonus_aed}}))
        # 1) new incentives — eligible, not yet paid, joined on/before the week end
        if ev["eligible"] and not state["paid"] and joined and joined <= week_end:
            if joined < start_cut:
                # already stopped / closed before the system started → settled outside the system, nothing deducted now
                base_pct = ev["clawback_pct"] if (ev["clawback_pct"] > 0 and not pol.get("historic_clawbacks")) else 0.0
                ext_groups.setdefault((ev["amount"], base_pct), []).append(inv)
                ext_marked += 1
                baselined += 1 if base_pct else 0
                state = {"paid": True, "amount": ev["amount"], "clawback_pct": base_pct, "inc": {}}
            else:
                ln = line_for(doc)
                ln["new"].append({"invoice_number": inv, "customer": doc.get("customer_name"), "scheme_type": doc.get("scheme_type"), "inst_amount": float(doc.get("first_installment_amount") or 0),
                                  "amount": ev["amount"], "joined": doc.get("invoice_date"), "late": joined < week_start})
                ln["gross"] = round(ln["gross"] + ev["amount"], 2)
                ops.append(UpdateOne({"invoice_number": inv}, {"$set": {"incentive.amount": ev["amount"], "incentive.rate_pct": pol["rate_pct"], "incentive.paid_run_id": run_id, "incentive.paid_week": _iso(week_start)}}))
                continue
        # 2) clawbacks on already-paid incentives (only the delta vs what was already deducted)
        if state["paid"] and ev["clawback_pct"] > state["clawback_pct"]:
            base_amt = state["amount"] or ev["amount"]
            delta_pct = ev["clawback_pct"] - state["clawback_pct"]
            amt = round(base_amt * delta_pct / 100, 2)
            if amt > 0:
                ln = line_for(doc)
                entry = {"invoice_number": inv, "customer": doc.get("customer_name"), "scheme_type": doc.get("scheme_type"), "pct": delta_pct, "total_pct": ev["clawback_pct"],
                         "amount": amt, "reason": ev["reason"], "paid_n": ev["paid_n"], "status": doc.get("pos_status"), "run_id": run_id, "at": _now().isoformat()}
                ln["clawbacks"].append(entry)
                ln["deductions"] = round(ln["deductions"] + amt, 2)
                ops.append(UpdateOne({"invoice_number": inv}, {"$push": {"incentive.clawbacks": entry}}))
    for i in range(0, len(ops), 500):
        await db[COL].bulk_write(ops[i:i + 500], ordered=False)
    for (amount, base_pct), invs in ext_groups.items():
        upd: dict = {"$set": {"incentive.amount": amount, "incentive.rate_pct": pol["rate_pct"], "incentive.paid_externally": True,
                              "incentive.paid_externally_marked_at": _now(), "incentive.paid_externally_run_id": run_id}}
        if base_pct:
            upd["$push"] = {"incentive.clawbacks": {"pct": base_pct, "total_pct": base_pct, "amount": 0.0, "baseline": True, "run_id": None, "marked_by_run_id": run_id, "at": _now().isoformat(),
                                                    "reason": "stopped / closed before the system started — settled outside the system"}}
        await db[COL].update_many({"invoice_number": {"$in": invs}}, upd)
    # carry-forward from the most recent earlier run
    prev = await db[RUNS].find_one({"week_start": {"$lt": _iso(week_start)}}, {"_id": 0, "lines": 1}, sort=[("week_start", -1)])
    carry = {ln.get("employee_id") or ln.get("name"): float(ln.get("carry_out") or 0) for ln in (prev or {}).get("lines", []) if float(ln.get("carry_out") or 0) < 0}
    for key, c in carry.items():
        ln = next((x for x in lines.values() if (x["employee_id"] or x["name"]) == key), None)
        if not ln:
            u = await db.users.find_one({"employee_id": key}, {"_id": 0, "name": 1, "branch_id": 1})
            ln = lines[key] = {"employee_id": key if u else "", "name": (u or {}).get("name") or key, "branch": normalize_branch((u or {}).get("branch_id") or "") or "—", "unlinked": not u,
                               "new": [], "clawbacks": [], "bonuses": [], "gross": 0.0, "bonus": 0.0, "deductions": 0.0, "carry_in": 0.0, "net": 0.0, "payable": 0.0, "carry_out": 0.0, "paid": False}
        ln["carry_in"] = round(c, 2)
    for ln in lines.values():
        ln["net"] = round(ln["gross"] + ln["bonus"] - ln["deductions"] + ln["carry_in"], 2)
        ln["payable"] = ln["net"] if ln["net"] > 0 else 0.0
        ln["carry_out"] = ln["net"] if ln["net"] < 0 else 0.0
        ln["new"].sort(key=lambda x: x["joined"] or "")
    out_lines = sorted(lines.values(), key=lambda x: (x["branch"], -x["payable"], x["name"]))
    last = await db[BATCHES].find_one({}, {"_id": 0, "uploaded_at": 1, "report_as_of": 1}, sort=[("uploaded_at", -1)])
    totals = {"gross": round(sum(x["gross"] for x in out_lines), 2), "bonus": round(sum(x["bonus"] for x in out_lines), 2), "deductions": round(sum(x["deductions"] for x in out_lines), 2),
              "payable": round(sum(x["payable"] for x in out_lines), 2), "carry_out": round(sum(x["carry_out"] for x in out_lines), 2),
              "sellers": len(out_lines), "new_schemes": sum(len(x["new"]) for x in out_lines), "clawbacks": sum(len(x["clawbacks"]) for x in out_lines), "bonuses": sum(len(x["bonuses"]) for x in out_lines),
              "marked_paid_externally": ext_marked, "baselined_before_system": baselined}
    run = {"run_id": run_id, "week_start": _iso(week_start), "week_end": _iso(week_end), "payout_date": _iso(payout_date), "status": "ready",
           "generated_at": _now().isoformat(), "generated_by": by, "policy": {k: pol[k] for k in ("rate_pct", "min_installment", "full_clawback_below_installments", "half_clawback_below_installments", "half_clawback_pct", "lapse_months", "streak_bonus_aed")},
           "report_as_of": (last or {}).get("report_as_of"), "report_uploaded_at": (last or {}).get("uploaded_at").isoformat() if last and isinstance(last.get("uploaded_at"), datetime) else None,
           "lines": out_lines, "totals": totals, "paid_branches": []}
    await db[RUNS].insert_one(dict(run))
    return run


def _scope_lines(run: dict, allowed: Optional[set]) -> dict:
    if allowed is None:
        return run
    r = dict(run)
    r["lines"] = [ln for ln in run.get("lines", []) if normalize_branch(ln.get("branch") or "") in allowed]
    r["totals"] = {**run["totals"], "gross": round(sum(x["gross"] for x in r["lines"]), 2), "bonus": round(sum(x.get("bonus", 0) for x in r["lines"]), 2), "deductions": round(sum(x["deductions"] for x in r["lines"]), 2),
                   "payable": round(sum(x["payable"] for x in r["lines"]), 2), "sellers": len(r["lines"]), "new_schemes": sum(len(x["new"]) for x in r["lines"]),
                   "clawbacks": sum(len(x["clawbacks"]) for x in r["lines"]), "bonuses": sum(len(x.get("bonuses") or []) for x in r["lines"]), "scoped": True}
    return r


async def _allowed_for(me: dict) -> Optional[set]:
    if (me.get("role") or "").lower() in HO_ROLES or me.get("is_admin") is True:
        return None
    al = await get_user_allowed_branches(db, str(me.get("employee_id") or ""))
    return None if al is None else {normalize_branch(b) for b in al}


def _can_pay(me: dict) -> bool:
    return bool(me) and ((me.get("role") or "").lower() in UPLOAD_ROLES | HO_ROLES or me.get("is_admin") is True)


@router.get("/scheme-payouts/runs")
async def list_runs(request: Request, limit: int = Query(12, ge=1, le=60)):
    me = current_actor(request)
    if not _is_management(me):
        raise HTTPException(status_code=403, detail="Not permitted")
    allowed = await _allowed_for(me)
    runs = await db[RUNS].find({}, {"_id": 0}).sort("week_start", -1).to_list(limit)
    out = []
    for r in runs:
        s = _scope_lines(r, allowed)
        s["lines_paid"] = sum(1 for ln in s["lines"] if ln.get("paid"))
        s.pop("lines", None)
        out.append(s)
    today = _today_uae()
    last_week = _week_start(today) - timedelta(days=7)
    pol = await load_policy()
    return {"runs": out, "suggested_week_start": _iso(last_week), "suggested_week_end": _iso(last_week + timedelta(days=6)), "today": _iso(today),
            "policy": {k: pol[k] for k in ("rate_pct", "min_installment", "full_clawback_below_installments", "half_clawback_below_installments", "half_clawback_pct", "lapse_months", "incentive_start_date", "auto_generate")},
            "can_generate": (me.get("role") or "").lower() in HO_ROLES or me.get("is_admin") is True, "can_pay": _can_pay(me)}


@router.get("/scheme-payouts/runs/{run_id}")
async def get_run(request: Request, run_id: str):
    me = current_actor(request)
    if not _is_management(me):
        raise HTTPException(status_code=403, detail="Not permitted")
    run = await db[RUNS].find_one({"run_id": run_id}, {"_id": 0})
    if not run:
        raise HTTPException(status_code=404, detail="Payout sheet not found")
    return _scope_lines(run, await _allowed_for(me))


def _build_run_pdf(run: dict, branch: Optional[str], generated_by: str) -> bytes:
    """pt.382 — printable Monday payout sheet (one section per store) for Accounts."""
    from io import BytesIO
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    BRAND, BRAND_LIGHT, GRID, RED = colors.HexColor("#9D174D"), colors.HexColor("#FDF2F8"), colors.HexColor("#E5E7EB"), colors.HexColor("#B91C1C")
    base = getSampleStyleSheet()
    title_st = ParagraphStyle("t", parent=base["Title"], fontSize=17, textColor=BRAND, alignment=0, spaceAfter=2)
    sub_st = ParagraphStyle("st", parent=base["Normal"], fontSize=9, textColor=colors.HexColor("#6B7280"), spaceAfter=6)
    sec_st = ParagraphStyle("se", parent=base["Heading2"], fontSize=12, textColor=colors.HexColor("#111827"), spaceBefore=8, spaceAfter=3)
    cell = ParagraphStyle("c", parent=base["Normal"], fontSize=7.5, leading=9)
    cell_red = ParagraphStyle("cr", parent=cell, textColor=RED)
    pol = run.get("policy") or {}
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title="Scheme Incentive Payout Sheet", author="Nishka One")
    lines = [ln for ln in run.get("lines", []) if not branch or normalize_branch(ln.get("branch") or "") == branch]
    stores: Dict[str, list] = {}
    for ln in lines:
        stores.setdefault(ln.get("branch") or "—", []).append(ln)

    def money(v: float) -> str:
        return f"{v:,.2f}"

    def tbl(body, widths, header_bg=BRAND, total=False):
        t = Table(body, colWidths=[w * mm for w in widths], repeatRows=1, hAlign="LEFT")
        st = [("BACKGROUND", (0, 0), (-1, 0), header_bg), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
              ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.25, GRID), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
              ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
              ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
        if total:
            st += [("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FCE7F3"))]
        t.setStyle(TableStyle(st))
        return t

    story: list = []
    first = True
    for store, sl in sorted(stores.items()):
        if not first:
            story.append(PageBreak())
        first = False
        story.append(Paragraph("Scheme Incentive Payout Sheet", title_st))
        story.append(Paragraph(f"Store <b>{store}</b> · Week {_ddmm(run['week_start'])} – {_ddmm(run['week_end'])} · Pay Monday {_ddmm(run['payout_date'])} · "
                               f"{pol.get('rate_pct', 5)}% of first instalment · 100% back below {pol.get('full_clawback_below_installments', 3)} paid · {pol.get('half_clawback_pct', 50)}% back below {pol.get('half_clawback_below_installments', 6)} paid"
                               f"{' · report as of ' + _ddmm(run['report_as_of']) if run.get('report_as_of') else ''} · Sheet {run['run_id'][:8]} · Printed {datetime.now().strftime('%d/%m/%Y %H:%M')} by {generated_by}", sub_st))
        # summary per seller
        story.append(Paragraph("Seller summary", sec_st))
        body = [["#", "Seller", "ID", "New schemes", "Gross (AED)", "Streak bonus", "Deductions (AED)", "Carried (AED)", "Net payable (AED)", "Status", "Signature"]]
        for i, ln in enumerate(sorted(sl, key=lambda x: -x["payable"]), 1):
            body.append([str(i), Paragraph(ln["name"] + (" (not linked)" if ln.get("unlinked") else ""), cell), ln.get("employee_id") or "—", str(len(ln["new"])), money(ln["gross"]),
                         money(ln.get("bonus", 0)) if ln.get("bonus") else "—",
                         money(-ln["deductions"]) if ln["deductions"] else "—", money(ln["carry_in"]) if ln["carry_in"] else "—", money(ln["payable"]),
                         ("PAID " + _ddmm((ln.get("paid_at") or "")[:10])) if ln.get("paid") else "due", ""])
        body.append(["", "Store total", "", str(sum(len(x["new"]) for x in sl)), money(sum(x["gross"] for x in sl)), money(sum(x.get("bonus", 0) for x in sl)) if any(x.get("bonus") for x in sl) else "—",
                     money(-sum(x["deductions"] for x in sl)) if any(x["deductions"] for x in sl) else "—",
                     money(sum(x["carry_in"] for x in sl)) if any(x["carry_in"] for x in sl) else "—", money(sum(x["payable"] for x in sl)), "", ""])
        story.append(tbl(body, [7, 52, 14, 18, 22, 20, 26, 22, 28, 22, 36], total=True))
        # detail: new schemes
        news = [(ln, n) for ln in sl for n in ln["new"]]
        if news:
            story.append(Paragraph(f"New schemes ({len(news)})", sec_st))
            body = [["Seller", "Customer", "Scheme", "Invoice", "Joined", "Inst. (AED)", "Incentive (AED)", "Note"]]
            for ln, n in sorted(news, key=lambda x: (x[0]["name"], x[1].get("joined") or "")):
                body.append([Paragraph(ln["name"], cell), Paragraph(n.get("customer") or "", cell), Paragraph(n.get("scheme_type") or "", cell), n["invoice_number"], _ddmm(n.get("joined")),
                             money(n["inst_amount"]), money(n["amount"]), "late (was pending)" if n.get("late") else ""])
            story.append(tbl(body, [48, 62, 34, 32, 20, 22, 24, 30]))
        # detail: deductions
        cbs = [(ln, c) for ln in sl for c in ln["clawbacks"]]
        if cbs:
            story.append(Paragraph(f"Deductions ({len(cbs)})", sec_st))
            body = [["Seller", "Customer", "Scheme", "Invoice", "Paid", "Status", "%", "Deduct (AED)", "Reason"]]
            for ln, c in sorted(cbs, key=lambda x: (x[0]["name"], -x[1]["amount"])):
                body.append([Paragraph(ln["name"], cell), Paragraph(c.get("customer") or "", cell), Paragraph(c.get("scheme_type") or "", cell), c["invoice_number"], f"{c.get('paid_n', 0)}",
                             Paragraph(str(c.get("status") or ""), cell), f"{c['pct']:.0f}%", Paragraph(money(c["amount"]), cell_red), Paragraph(c.get("reason") or "", cell)])
            story.append(tbl(body, [40, 52, 30, 30, 12, 24, 12, 24, 48], header_bg=RED))
        # detail: streak bonuses
        bns = [(ln, b) for ln in sl for b in ln.get("bonuses") or []]
        if bns:
            story.append(Paragraph(f"Payment-streak bonuses ({len(bns)}) — customer reached {pol.get('half_clawback_below_installments', 6)} on-time payments", sec_st))
            body = [["Seller", "Customer", "Scheme", "Invoice", "Paid", "Bonus (AED)"]]
            for ln, b in sorted(bns, key=lambda x: x[0]["name"]):
                body.append([Paragraph(ln["name"], cell), Paragraph(b.get("customer") or "", cell), Paragraph(b.get("scheme_type") or "", cell), b["invoice_number"], str(b.get("paid_n", "")), money(b["amount"])])
            story.append(tbl(body, [60, 80, 40, 36, 16, 26], header_bg=colors.HexColor("#047857")))
        story.append(Spacer(1, 8))
        story.append(Paragraph("Prepared by: ______________________    Checked by (Accounts): ______________________    Approved by (Store Director): ______________________", sub_st))
    if not stores:
        story.append(Paragraph("Scheme Incentive Payout Sheet", title_st))
        story.append(Paragraph(f"Week {_ddmm(run['week_start'])} – {_ddmm(run['week_end'])}: nothing payable{' for ' + branch if branch else ''}.", sub_st))
    doc.build(story)
    return buf.getvalue()


@router.get("/scheme-payouts/runs/{run_id}/pdf")
async def run_pdf(request: Request, run_id: str, branch: Optional[str] = Query(None)):
    import asyncio
    from fastapi.responses import Response
    me = current_actor(request)
    if not _is_management(me):
        raise HTTPException(status_code=403, detail="Not permitted")
    run = await db[RUNS].find_one({"run_id": run_id}, {"_id": 0})
    if not run:
        raise HTTPException(status_code=404, detail="Payout sheet not found")
    allowed = await _allowed_for(me)
    b = normalize_branch(branch) if branch else None
    if allowed is not None and b and b not in allowed:
        raise HTTPException(status_code=403, detail="That store is outside your scope")
    scoped = _scope_lines(run, allowed)
    content = await asyncio.to_thread(_build_run_pdf, scoped, b, str(me.get("name") or me.get("employee_id") or ""))
    fname = f"scheme_payout_{run['week_start']}_{(b or 'all').replace(' ', '_')}.pdf"
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{fname}"'})


@router.post("/scheme-payouts/generate")
async def generate(request: Request, week_start: Optional[str] = Query(None)):
    me = current_actor(request)
    if not ((me.get("role") or "").lower() in HO_ROLES or me.get("is_admin") is True):
        raise HTTPException(status_code=403, detail="Only HR / head office can generate the payout sheet")
    today = _today_uae()
    ws = _d(week_start) if week_start else _week_start(today) - timedelta(days=7)
    if not ws:
        raise HTTPException(status_code=400, detail="week_start must be YYYY-MM-DD")
    ws = _week_start(ws)
    if ws + timedelta(days=6) >= today and not week_start:
        raise HTTPException(status_code=400, detail="The week has not ended yet")
    run = await generate_run(ws, str(me.get("employee_id") or ""))
    return run


@router.post("/scheme-payouts/runs/{run_id}/pay")
async def pay_run(request: Request, run_id: str, body: dict = Body(default={})):
    me = current_actor(request)
    if not _can_pay(me):
        raise HTTPException(status_code=403, detail="Not permitted to mark payouts")
    run = await db[RUNS].find_one({"run_id": run_id}, {"_id": 0})
    if not run:
        raise HTTPException(status_code=404, detail="Payout sheet not found")
    allowed = await _allowed_for(me)
    branch = normalize_branch(str(body.get("branch") or "")) or None
    ids = set(body.get("employee_ids") or [])
    ref = str(body.get("reference") or "").strip()
    if allowed is not None and branch and branch not in allowed:
        raise HTTPException(status_code=403, detail="That store is outside your scope")
    pol = await load_policy()
    paid_now = []
    for ln in run["lines"]:
        if ln.get("paid"):
            continue
        b = normalize_branch(ln.get("branch") or "")
        if allowed is not None and b not in allowed:
            continue
        if branch and b != branch:
            continue
        if ids and ln.get("employee_id") not in ids:
            continue
        ln["paid"], ln["paid_at"], ln["paid_by"], ln["reference"] = True, _now().isoformat(), me.get("employee_id"), ref
        if ln["payable"] > 0 and ln.get("employee_id"):
            await db[PAYMENTS].insert_one({"payment_id": str(uuid.uuid4()), "employee_id": ln["employee_id"], "amount": ln["payable"], "payment_date": _iso(_today_uae()),
                                           "period_start": run["week_start"], "period_end": run["week_end"], "payment_reference": ref or None, "paid_by": me.get("employee_id"),
                                           "notes": f"Scheme incentive · week {_ddmm(run['week_start'])}–{_ddmm(run['week_end'])} · {len(ln['new'])} new, {len(ln['clawbacks'])} deduction(s)",
                                           "incentive_type": "scheme", "run_id": run_id, "created_at": datetime.utcnow()})
        paid_now.append(ln)
    if not paid_now:
        raise HTTPException(status_code=400, detail="Nothing left to pay in your scope")
    status = "paid" if all(x.get("paid") for x in run["lines"]) else "partial"
    await db[RUNS].update_one({"run_id": run_id}, {"$set": {"lines": run["lines"], "status": status, "last_paid_at": _now().isoformat(), "last_paid_by": me.get("employee_id")}})
    notified = 0
    if pol.get("notify_sellers_on_pay"):
        from routes.whatsapp_service import send_whatsapp_text
        users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": [x["employee_id"] for x in paid_now if x.get("employee_id")]}}, {"_id": 0, "employee_id": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1})}
        for ln in paid_now:
            if not ln.get("employee_id"):
                continue
            head = f"💰 Scheme incentive · week {_ddmm(run['week_start'])}–{_ddmm(run['week_end'])}"
            body_txt = (f"AED {ln['payable']:,.2f} paid" if ln["payable"] > 0 else "No payout this week") + f" · {len(ln['new'])} new scheme{'s' if len(ln['new']) != 1 else ''} (AED {ln['gross']:,.2f})"
            if ln["deductions"]:
                body_txt += f" · deductions AED {ln['deductions']:,.2f} ({len(ln['clawbacks'])} customer{'s' if len(ln['clawbacks']) != 1 else ''} stopped / withdrew)"
            if ln["carry_in"]:
                body_txt += f" · carried AED {ln['carry_in']:,.2f}"
            if ln["carry_out"]:
                body_txt += f" · AED {abs(ln['carry_out']):,.2f} will be adjusted next week"
            await create_bulk_notifications([ln["employee_id"]], head, body_txt, "scheme_payout", reference_type="scheme_payout_run", reference_id=run_id)
            u = users.get(ln["employee_id"]) or {}
            mobile = normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile"))
            if mobile:
                try:
                    await send_whatsapp_text(mobile, f"{head} | {body_txt}", context={"module": "routes.scheme_payouts", "kind": "scheme_payout", "employee_id": ln["employee_id"]})
                except Exception as e:  # noqa: BLE001
                    logger.warning("scheme payout WA failed for %s: %s", ln["employee_id"], e)
            notified += 1
    return {"success": True, "run_id": run_id, "status": status, "paid_lines": len(paid_now), "amount": round(sum(x["payable"] for x in paid_now), 2), "notified": notified}


async def _notify_sheet_ready(run: dict):
    """Monday morning: HR/HO + store managers/directors get 'sheet ready'."""
    from routes.whatsapp_service import send_whatsapp_text
    tot = run["totals"]
    head = f"📋 Scheme payout sheet ready · week {_ddmm(run['week_start'])}–{_ddmm(run['week_end'])}"
    body_txt = f"AED {tot['payable']:,.2f} payable to {tot['sellers']} seller{'s' if tot['sellers'] != 1 else ''} · {tot['new_schemes']} new schemes · {tot['clawbacks']} deduction{'s' if tot['clawbacks'] != 1 else ''}"
    if run.get("report_as_of"):
        body_txt += f" · report as of {_ddmm(run['report_as_of'])}"
    body_txt += " · open Scheme Payouts to mark paid by 12:00"
    people = await db.users.find({"is_active": {"$ne": False}, "role": {"$in": ["hr", "superadmin", "director", "manager", "coo", "md", "chairman"]}},
                                 {"_id": 0, "employee_id": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "role": 1, "branch_id": 1}).to_list(None)
    run_branches = {normalize_branch(ln.get("branch") or "") for ln in run["lines"]}
    targets = [u for u in people if (u.get("role") or "").lower() in HO_ROLES or normalize_branch(u.get("branch_id") or "") in run_branches]
    await create_bulk_notifications([u["employee_id"] for u in targets], head, body_txt, "scheme_payout_ready", reference_type="scheme_payout_run", reference_id=run["run_id"])
    for u in targets:
        mobile = normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile"))
        if mobile:
            try:
                await send_whatsapp_text(mobile, f"{head} | {body_txt}", context={"module": "routes.scheme_payouts", "kind": "scheme_payout_ready", "employee_id": u["employee_id"]})
            except Exception as e:  # noqa: BLE001
                logger.warning("sheet-ready WA failed for %s: %s", u["employee_id"], e)


# ───────────────────────────── CRM: scheme customers ─────────────────────────────
# pt.390 — portal "Scheme Customers" module: sort options, state labels, upload recency
STATE_LABEL = {"overdue": "Overdue", "due_soon": "Due this week", "pending": "Pending 1st payment", "lapsed": "Stopped (lapsed)", "active": "Active · up to date",
               "completed": "Completed", "transferred": "Fund Transfer", "withdrawn": "Fund Withdraw / Closed"}
OPEN_STATES = ["overdue", "due_soon", "pending", "lapsed", "active"]


def _remind_kind(d: dict):
    from routes.scheme_reminders import kind_of
    return kind_of(d)
DUE_KINDS = {"due_today": 0, "due_24h": 1, "due_7d": 7}  # pt.395 — days ahead from today (UAE)
FU_KINDS = ("missed", "promised", "no_answer", "uncontacted", "paid_recent", "part_paid") + tuple(DUE_KINDS)
SORTS = {"due": [("crm.list_rank", 1), ("crm.days_overdue", -1), ("next_payment_date", 1)],   # pt.598 — Pending 1st payment first, then most overdue "months_missed": [("crm.months_missed", -1), ("crm.amount_due", -1)],
         "amount_due": [("crm.amount_due", -1), ("crm.days_overdue", -1)], "paid_desc": [("installments_paid", -1), ("paid_amount", -1)], "paid_asc": [("installments_paid", 1), ("paid_amount", 1)],
         "paid_amount": [("paid_amount", -1)], "balance": [("balance_amount", -1)], "next_due": [("next_payment_date", 1)], "customer": [("customer_name", 1)], "joined": [("invoice_date", -1)],
         "seller": [("employee_name", 1), ("customer_name", 1)], "promise": [("followup.promised_date", 1), ("crm.days_overdue", -1)]}
SCHEME_STALE_DAYS = 8


def _fu_filter(kind: str, today_iso: str, since: Optional[datetime] = None) -> dict:
    """pt.392 — follow-up buckets: promised (promise still ahead) · missed (promise date passed, still not paying) · no_answer · uncontacted (overdue/stopped, never called).
    pt.393 — paid_recent: customers whose instalments / paid amount went UP in the latest report upload (merge of the new file over the old).
    pt.395 — due_today / due_24h / due_7d: running schemes whose next instalment falls today / by tomorrow / within 7 days."""
    if kind in DUE_KINDS:
        end = (date.fromisoformat(today_iso) + timedelta(days=DUE_KINDS[kind])).isoformat()
        return {"next_payment_date": {"$gte": today_iso, "$lte": end}, "crm.state": {"$in": OPEN_STATES}}
    if kind == "part_paid":  # pt.492 — paid amount is not a whole number of instalments
        from routes.scheme_part_payments import mongo_filter
        return mongo_filter()
    if kind == "paid_recent":
        return {"paid_history": {"$elemMatch": {"at": {"$gte": since}}}} if since else {"_id": None}
    if kind == "promised":
        return {"followup.promised_date": {"$gte": today_iso}, "crm.state": {"$in": OPEN_STATES}}
    if kind == "missed":
        return {"followup.promised_date": {"$lt": today_iso, "$ne": None}, "crm.state": {"$in": ["overdue", "lapsed", "due_soon"]}}
    if kind == "no_answer":
        return {"followup.outcome": "no_answer", "crm.state": {"$in": OPEN_STATES}}
    if kind == "uncontacted":
        return {"$or": [{"followup.count": {"$exists": False}}, {"followup.count": 0}], "crm.state": {"$in": ["overdue", "lapsed"]}}
    return {}  # the POS Installment Report is uploaded weekly before the Monday payout


async def scheme_upload_recency(limit: int = 10) -> dict:
    """Last POS Installment Report uploads + how stale the scheme data is (shown on the Scheme Customers page)."""
    rows = await db[BATCHES].find({}, {"_id": 0}).sort("uploaded_at", -1).to_list(limit)
    for r in rows:
        ua = r.get("uploaded_at")
        if isinstance(ua, datetime):
            r["uploaded_at"] = (ua if ua.tzinfo else ua.replace(tzinfo=timezone.utc)).isoformat()
        r["unmatched_count"] = len(r.get("unmatched") or [])
        r.pop("unmatched", None)
    last = rows[0] if rows else None
    days = None
    if last and last.get("uploaded_at"):
        try:
            days = max(0, (_now() - datetime.fromisoformat(last["uploaded_at"])).days)
        except ValueError:
            days = None
    return {"last": last, "days_since_last": days, "stale_after_days": SCHEME_STALE_DAYS, "stale": days is not None and days >= SCHEME_STALE_DAYS, "recent": rows}


def _state(doc: dict, ev: dict, today: date) -> str:
    st = (doc.get("pos_status") or "").strip().upper()
    if st == "PENDING":
        return "pending"
    if ev["ended"]:
        return "transferred" if st == "FUND TRANSFER" else "withdrawn"
    if ev["completed"]:
        return "completed"
    if ev["lapsed"]:
        return "lapsed"
    if ev["days_overdue"] > 0:
        return "overdue"
    nxt = _d(doc.get("next_payment_date"))
    if nxt and 0 <= (nxt - today).days <= 7:
        return "due_soon"
    return "active"


@router.get("/scheme-customers")
async def scheme_customers(request: Request, branch: Optional[str] = Query(None), state: Optional[str] = Query(None), q: Optional[str] = Query(None),
                           seller: Optional[str] = Query(None), streak: int = Query(0, ge=0, le=6), limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0),
                           sort: str = Query("due"), with_upload: bool = Query(False), fu: Optional[str] = Query(None), export: bool = Query(False)):
    """Role-scoped scheme customer list: salesperson → own customers; manager/director → their stores; HR/HO → all.
    pt.390 — `sort` (due | months_missed | amount_due | paid_desc | paid_asc | paid_amount | balance | next_due | customer | joined | seller),
    `state=open` (every running state), `totals` and `with_upload` (last upload + staleness) for the portal Scheme Customers module."""
    me = current_actor(request)
    my_id = str(me.get("employee_id") or "")
    pol = await load_policy()
    today = _today_uae()
    query: dict = {"source": "pos_report"}
    allowed = None
    # pt.395 — store heads: pinned to their customer store(s), list only through a filter, never upload
    from helpers.customer_access import can_upload_customer_data, store_head_branches
    sh = await store_head_branches(my_id)
    store_head = sh is not None
    if not store_head and not _is_management(me) and await can_upload_customer_data(me):
        from routes.scheme_crm import followup_scope as _fs0
        if not (await _fs0(me)).get("ok"):  # pt.489 — Accounts uploaders (Akhil / Bimal): upload box + history only, no customer data
            return {"upload_only": True, "can_upload": True, "rows": [], "total": 0, "upload": (await scheme_upload_recency(5)) if with_upload else None}
    if store_head:
        allowed = sh
        query["store_branch"] = {"$in": sorted(allowed)}
    elif not _is_management(me):
        query["employee_id"] = my_id
    else:
        allowed = await _allowed_for(me)
        if allowed is not None:
            query["store_branch"] = {"$in": sorted(allowed)}
    scope_q = dict(query)  # pt.489 — the store picker always lists every store in scope, whichever one is selected
    if branch:
        b = normalize_branch(branch)
        if allowed is not None and b not in allowed:
            raise HTTPException(status_code=403, detail="That store is outside your scope")
        query["store_branch"] = b
    if seller and (store_head or _is_management(me)):
        if seller.lower() == "direct":  # pt.458 — Direct = no salesperson at all on the POS invoice
            query["employee_id"] = {"$in": [None, ""]}
            query["employee_name"] = {"$in": [None, ""]}
        else:  # employee id, or an unlinked POS name exactly (case-insensitive)
            query["$and"] = [{"$or": [{"employee_id": seller}, {"employee_name": {"$regex": f"^{re.escape(seller.strip())}$", "$options": "i"}}]}]
    if q and q.strip():
        from routes.scheme_reminders import search_or
        query["$or"] = search_or(q)  # pt.490 — also scheme name, and phone-like text matches the mobile digits
    # pt.385 — crm.* is materialised on every row (refreshed per day / per import / per policy change) → indexed counts + one page fetch
    from routes.scheme_crm import ensure_crm_fresh
    pol = await ensure_crm_fresh(pol)
    counts: Dict[str, int] = {}
    total_all = 0
    totals = {"open": 0, "amount_due": 0.0, "overdue_amount": 0.0, "paid_amount": 0.0, "balance": 0.0}
    async for g in db[COL].aggregate([{"$match": query}, {"$group": {"_id": "$crm.state", "n": {"$sum": 1}, "s3": {"$sum": {"$cond": [{"$eq": ["$crm.streak", 3]}, 1, 0]}}, "s6": {"$sum": {"$cond": [{"$eq": ["$crm.streak", 6]}, 1, 0]}},
                                                                   "due": {"$sum": {"$ifNull": ["$crm.amount_due", 0]}}, "paid": {"$sum": {"$ifNull": ["$paid_amount", 0]}}, "bal": {"$sum": {"$ifNull": ["$balance_amount", 0]}}}}]):
        st = g["_id"] or "active"
        counts[st] = g["n"]
        counts["streak_3"] = counts.get("streak_3", 0) + g["s3"]
        counts["streak_6"] = counts.get("streak_6", 0) + g["s6"]
        total_all += g["n"]
        totals["paid_amount"] += float(g["paid"] or 0)
        if st in OPEN_STATES:
            totals["open"] += g["n"]
            totals["amount_due"] += float(g["due"] or 0)
            totals["balance"] += float(g["bal"] or 0)
        if st in ("overdue", "lapsed"):
            totals["overdue_amount"] += float(g["due"] or 0)
    for k in ("amount_due", "overdue_amount", "paid_amount", "balance"):
        totals[k] = round(totals[k], 2)
    f = dict(query)
    if state == "open":
        f["crm.state"] = {"$in": OPEN_STATES}
    elif state:
        f["crm.state"] = state
    if streak:
        f["crm.streak"] = streak
    t_iso = _iso(today)
    latest_batch = await db[BATCHES].find_one({}, {"_id": 0, "uploaded_at": 1, "report_as_of": 1, "batch_id": 1, "paid_progress": 1, "paid_progress_amount": 1, "recovered_from_overdue": 1}, sort=[("uploaded_at", -1)]) or {}
    since = latest_batch.get("uploaded_at")
    if isinstance(since, datetime) and since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    # paid_history.at is stored as the batch's own `now`; allow a few seconds of skew
    since_q = (since - timedelta(seconds=5)) if isinstance(since, datetime) else None
    if fu:
        ff = _fu_filter(fu, t_iso, since_q)
        if not ff:
            raise HTTPException(status_code=400, detail="fu must be one of " + ", ".join(FU_KINDS))
        f = {"$and": [f, ff]}
    fu_counts = {k: await db[COL].count_documents({"$and": [query, _fu_filter(k, t_iso, since_q)]}) for k in FU_KINDS}
    # pt.395 — a store head only ever sees a FILTERED list (state / due bucket / follow-up bucket / search / seller)
    filter_required = store_head and not (fu or (q or "").strip() or (seller or "").strip() or (state and state not in ("open", "all")))
    if filter_required:
        total, docs = 0, []
    else:
        total = await db[COL].count_documents(f)
        docs = await db[COL].find(f, LEAN).sort((SORTS.get(sort) or SORTS["due"]) + [("invoice_number", 1)]).skip(offset).limit(limit).to_list(None)  # stable pages on ties
    from routes.scheme_crm import _wa_text  # pt.391 — same WhatsApp text as the follow-up desk
    from routes.scheme_part_payments import row_view as _part_view
    from urllib.parse import quote as _q
    contacts = pol.get("store_contacts") or {}
    rows = []
    for d in docs:
        ev = evaluate(d, pol, today)
        crm = d.get("crm") or {}
        s = crm.get("state") or _state(d, ev, today)
        paid = _paid_so_far(d, pol)
        mobile_intl = normalize_phone_intl(d.get("mobile")) or ""
        fup = d.get("followup") or {}
        fu_last = fup.get("last_at")
        if isinstance(fu_last, datetime):
            fu_last = (fu_last if fu_last.tzinfo else fu_last.replace(tzinfo=timezone.utc)).isoformat()
        if s in ("overdue", "lapsed"):
            wa_text = _wa_text(d, pol, (contacts.get(d.get("store_branch") or "") or ""))
        elif s in OPEN_STATES:  # up to date / due soon / pending → the polite "due" wording, not the overdue one
            try:
                wa_text = pol["customer_nudge_template"].format(customer=(d.get("customer_name") or "Customer").title(), scheme=(d.get("scheme_type") or "scheme").title(),
                                                                amount=f"{float(d.get('first_installment_amount') or 0):,.0f}", due=_ddmm(d.get("next_payment_date")) if d.get("next_payment_date") else "your next due date",
                                                                branch=(d.get("store_branch") or "").title(), seller=(d.get("employee_name") or "your advisor").title())
            except (KeyError, IndexError, ValueError):
                wa_text = pol["customer_nudge_template"]
        else:
            wa_text = ""
        promised = fup.get("promised_date")
        paid_recent = None
        ph = d.get("paid_history") or []
        if ph and since_q is not None:
            lastp = ph[-1]
            pat = lastp.get("at")
            if isinstance(pat, datetime):
                pat = pat if pat.tzinfo else pat.replace(tzinfo=timezone.utc)
                if pat >= since_q:
                    paid_recent = {"from": lastp.get("from"), "to": lastp.get("to"), "amount": round(float(lastp.get("amount_to") or 0) - float(lastp.get("amount_from") or 0), 2) if lastp.get("amount_to") is not None else None,
                                   "report_as_of": lastp.get("report_as_of"), "was_overdue": bool(lastp.get("was_overdue"))}
        rows.append({"paid_recent": paid_recent, "part_payment": _part_view(d), "tel": f"tel:{mobile_intl}" if mobile_intl else None, "wa_link": f"https://wa.me/{mobile_intl.lstrip('+')}?text={_q(wa_text)}" if (mobile_intl and wa_text) else None,
                     "remind_kind": _remind_kind(d),  # pt.489/490 — one-click template reminder: 'overdue' | 'due_soon' | None
                     "can_remind": bool(_remind_kind(d)),
                     "wa_reminder_at": (lambda v: (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).isoformat() if isinstance(v, datetime) else v)(fup.get("wa_reminder_at")),
                     "followup": {"count": int(fup.get("count") or 0), "last_at": fu_last, "channel": fup.get("channel"), "outcome": fup.get("outcome"), "by_name": fup.get("by_name"), "promised_date": promised,
                                  "promise_missed": bool(promised and promised < t_iso and s in ("overdue", "lapsed", "due_soon")), "note": fup.get("note")},
                     "invoice_number": d["invoice_number"], "customer": d.get("customer_name"), "mobile": mobile_intl or d.get("mobile"), "scheme_type": d.get("scheme_type"), "redemption_on": d.get("redemption_on"),
                     "inst_amount": float(d.get("first_installment_amount") or 0), "paid_n": int(d.get("installments_paid") or 0), "total_n": d.get("installments_total"),
                     "paid_amount": float(d.get("paid_amount") or 0), "balance": float(d.get("balance_amount") or 0), "joined": d.get("invoice_date"), "maturity": d.get("maturity_date"),
                     "next_payment_date": d.get("next_payment_date"), "last_payment_date": d.get("last_installment_date"), "status": d.get("pos_status"), "state": s,
                     "days_overdue": ev["days_overdue"], "months_missed": int(crm.get("months_missed") or 0) if ev["days_overdue"] else 0, "amount_due": round(float(crm.get("amount_due") or 0), 2), "branch": d.get("store_branch"),
                     "seller": d.get("employee_name") or DIRECT_LABEL, "seller_id": d.get("employee_id"), "direct": not d.get("employee_id") and not d.get("employee_name"),
                     "seller_assigned": bool(d.get("seller_assigned")), "streak": int(crm.get("streak") or 0),
                     "incentive": {"amount": paid["amount"] or ev["amount"], "paid": paid["paid"], "externally": bool(paid["inc"].get("paid_externally")), "clawback_pct": paid["clawback_pct"],
                                   "stage": ev["stage"], "due_pct": ev["clawback_pct"]}})
    last = await db[BATCHES].find_one({}, {"_id": 0, "uploaded_at": 1, "report_as_of": 1}, sort=[("uploaded_at", -1)])
    if last and isinstance(last.get("uploaded_at"), datetime):
        last["uploaded_at"] = last["uploaded_at"].isoformat()
    sellers = sorted({(s["_id"]["id"], s["_id"]["name"] or "") async for s in db[COL].aggregate([{"$match": {**query, "employee_id": {"$nin": [None, ""]}}}, {"$group": {"_id": {"id": "$employee_id", "name": "$employee_name"}}}])}, key=lambda x: x[1])
    branch_set = {normalize_branch(b) or "—" for b in await db[COL].distinct("store_branch", scope_q)}
    if store_head or _is_management(me):  # pt.489 — a new store (Al Quoz) is listed before its first scheme customer
        async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1}):
            b = normalize_branch(str(m.get("value") or ""))
            if b and b not in ("HO", "HEAD OFFICE") and (allowed is None or b in allowed):
                branch_set.add(b)
    branches = sorted(branch_set)
    scope = "store_head" if store_head else ("mine" if not _is_management(me) else ("branches" if allowed else "all"))
    if (store_head or scope == "branches") and not filter_required and offset == 0:  # pt.396 — audit trail for store-level viewers
        from helpers.customer_access import log_customer_access
        log_customer_access(me, "scheme", "export" if export else "view", [query["store_branch"]] if isinstance(query.get("store_branch"), str) else (allowed or []),
                            {"state": state, "fu": fu, "q": (q or "").strip(), "seller": seller, "streak": streak or None, "sort": sort}, total if export else len(docs), total, store_head)
    from routes.scheme_crm import followup_scope as _fscope
    _fs = await _fscope(me)
    can_log = bool(_fs.get("ok")) and (_fs.get("mode") in ("management", "store_head") or await verify_permission(my_id, "scheme_followup", "edit"))
    can_assign = bool(_fs.get("ok")) and _fs.get("mode") in ("management", "store_head")  # pt.458
    base_q = {k: v for k, v in query.items() if k not in ("employee_id", "employee_name", "$or", "$and")} if (store_head or _is_management(me)) else dict(query)
    st_q = {"crm.state": {"$in": OPEN_STATES}} if state == "open" else {"crm.state": state} if state and state != "all" else {}   # pt.598 — the chip follows the tab
    direct_count = await db[COL].count_documents({**base_q, **st_q, "employee_id": {"$in": [None, ""]}, "employee_name": {"$in": [None, ""]}})
    from routes.scheme_auto_reminders import can_edit as _auto_can_edit
    return {"rows": rows, "total": total, "counts": counts, "all": total_all, "today": _iso(today), "report": last, "scope": scope, "totals": totals, "sort": sort if sort in SORTS else "due",
            "store_head": store_head, "filter_required": filter_required, "store_branches": sorted(allowed) if (store_head and allowed) else None,
            "state_labels": STATE_LABEL, "upload": (await scheme_upload_recency(5)) if with_upload else None, "can_log_followup": can_log, "fu": fu, "fu_counts": fu_counts,
            "can_assign_seller": can_assign, "direct_count": direct_count, "seller_filter": seller or "",
            "latest_report": {"as_of": latest_batch.get("report_as_of"), "uploaded_at": since.isoformat() if isinstance(since, datetime) else None, "paid_progress": latest_batch.get("paid_progress"),
                              "paid_progress_amount": latest_batch.get("paid_progress_amount"), "recovered_from_overdue": latest_batch.get("recovered_from_overdue")},
            "can_upload": await can_upload_customer_data(me),
            "can_auto": _auto_can_edit(me),  # pt.491 — Automatic reminders card
            "my_payout": await my_payout_line(str(me.get("employee_id") or "")) if scope == "mine" else None,
            "branches": branches, "sellers": [{"employee_id": a, "name": b} for a, b in sellers], "policy": {k: pol[k] for k in ("rate_pct", "full_clawback_below_installments", "half_clawback_below_installments", "lapse_months")}}


# ───────────────────────────── customer nudges ─────────────────────────────
async def run_customer_nudges(dry_run: bool = False, by: str = "scheduler") -> dict:
    pol = await load_policy()
    if not pol.get("customer_nudge_enabled") and not dry_run:
        return {"skipped": True, "reason": "customer nudges are switched off in the scheme policy"}
    from routes.scheme_auto_reminders import auto_enabled
    if not dry_run and await auto_enabled():  # pt.491 — the automatic reminders replace this nudge
        return {"skipped": True, "reason": "the automatic scheme reminders (Scheme Customers) are on"}
    from routes.whatsapp_service import send_whatsapp_text
    today = _today_uae()
    due = today + timedelta(days=int(pol["customer_nudge_days_before"]))
    docs = await db[COL].find({"source": "pos_report", "pos_status": {"$regex": "^(active|overdue)$", "$options": "i"}, "next_payment_date": _iso(due), "mobile": {"$nin": [None, ""]}}, LEAN).to_list(None)
    done = {(r["invoice_number"], r["due"]) async for r in db[NUDGE_LOG].find({"due": _iso(due)}, {"_id": 0, "invoice_number": 1, "due": 1})}
    sent, skipped, failed = [], 0, 0
    for d in docs:
        if (d["invoice_number"], _iso(due)) in done:
            skipped += 1
            continue
        mobile = normalize_phone_intl(d.get("mobile"))
        if not mobile:
            skipped += 1
            continue
        text = pol["customer_nudge_template"].format(customer=(d.get("customer_name") or "Customer").title(), scheme=(d.get("scheme_type") or "scheme").title(),
                                                     amount=f"{float(d.get('first_installment_amount') or 0):,.0f}", due=_ddmm(_iso(due)), branch=(d.get("store_branch") or "").title(),
                                                     seller=(d.get("employee_name") or "").title())
        row = {"invoice_number": d["invoice_number"], "customer": d.get("customer_name"), "mobile": mobile[-4:].rjust(len(mobile), "•"), "due": _iso(due), "amount": float(d.get("first_installment_amount") or 0), "seller": d.get("employee_name")}
        if not dry_run:
            try:
                r = await send_whatsapp_text(mobile, text, context={"module": "routes.scheme_payouts", "kind": "scheme_customer_nudge", "invoice_number": d["invoice_number"]})
                ok = bool(r.get("success"))
            except Exception as e:  # noqa: BLE001
                ok, r = False, {"error": str(e)}
            row["result"] = "sent" if ok else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            failed += 0 if ok else 1
            await db[NUDGE_LOG].insert_one({**row, "mobile_full": mobile, "text": text, "at": _now(), "by": by, "ok": ok})
        sent.append(row)
    res = {"at": _now().isoformat(), "dry_run": dry_run, "due_date": _iso(due), "candidates": len(docs), "sent": len(sent), "skipped": skipped, "failed": failed, "rows": sent[:50], "by": by}
    if not dry_run:
        await db.settings.update_one({"setting_type": "scheme_customer_nudge_last_run"}, {"$set": {"setting_type": "scheme_customer_nudge_last_run", "run": res}}, upsert=True)
    return res


@router.post("/scheme-customer-nudges/run")
async def customer_nudges_run(request: Request, dry_run: bool = Query(True)):
    me = current_actor(request)
    if not ((me.get("role") or "").lower() in HO_ROLES or me.get("is_admin") is True):
        raise HTTPException(status_code=403, detail="Only HR / head office can send customer reminders")
    return await run_customer_nudges(dry_run=dry_run, by=str(me.get("employee_id") or ""))


@router.get("/scheme-customer-nudges/status")
async def customer_nudges_status(request: Request):
    doc = await db.settings.find_one({"setting_type": "scheme_customer_nudge_last_run"}, {"_id": 0, "run": 1})
    recent = await db[NUDGE_LOG].find({}, {"_id": 0, "mobile_full": 0, "text": 0}).sort("at", -1).to_list(30)
    for r in recent:
        if isinstance(r.get("at"), datetime):
            r["at"] = r["at"].isoformat()
    return {"last_run": (doc or {}).get("run"), "recent": recent}


# ───────────────────────────── cron ─────────────────────────────
_SEEN: Dict[str, float] = {}


def _gate(request: Request, prefix: str):
    secret = os.environ.get("WEBHOOK_CRON_SECRET") or ""
    auth = request.headers.get("authorization") or ""
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    run_id = prefix + (request.headers.get("x-webhook-id") or _now().strftime("%Y%m%dT%H%M"))
    now = _now().timestamp()
    for k in [k for k, v in _SEEN.items() if now - v > 86400]:
        _SEEN.pop(k, None)
    if run_id in _SEEN:
        return run_id, True
    _SEEN[run_id] = now
    return run_id, False


@cron_router.post("/scheme-weekly-payout")
async def cron_weekly_payout(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    run_id, dup = _gate(request, "scheme-payout:")
    if dup:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)

    async def work():
        try:
            logger.info("[scheme-payout] %s → %s", run_id, await run_weekly_payout_job())
        except Exception as e:  # noqa: BLE001
            logger.error("[scheme-payout] %s failed: %s", run_id, e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)


@cron_router.post("/scheme-customer-nudges")
async def cron_customer_nudges(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    run_id, dup = _gate(request, "scheme-nudge:")
    if dup:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)

    async def work():
        logger.info("[scheme-nudge] %s → %s", run_id, await run_customer_nudge_job())

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)


# ───────────────────────────── Monday overdue follow-up sheet (e-mail per store) ─────────────────────────────
SHEET_LOG = "scheme_overdue_sheet_log"
SHEET_COLS = ["Customer", "Mobile", "Scheme", "Paid", "Inst. AED", "Due date", "Days", "Months", "Amount due"]


def _due_amount(r: dict) -> float:
    inst = float(r.get("first_installment_amount") or 0)
    due = inst * max(int(r.get("months_missed") or 1), 1)
    bal = r.get("balance_amount")
    return round(min(due, float(bal)) if bal not in (None, "", 0) else due, 2)


def _overdue_sections(rows: list) -> list:
    by_seller: Dict[str, list] = {}
    for r in rows:
        by_seller.setdefault(r.get("employee_name") or r.get("sales_person_raw") or "— no seller —", []).append(r)
    out = []
    for seller, items in sorted(by_seller.items(), key=lambda kv: -sum(_due_amount(i) for i in kv[1])):
        items.sort(key=lambda x: -x["days_overdue"])
        amt = sum(_due_amount(i) for i in items)
        out.append({"seller": seller, "customers": len(items), "amount_due": round(amt, 2), "three_months_plus": sum(1 for i in items if i["months_missed"] >= 3),
                    "heading": f"{seller} — {len(items)} customer{'s' if len(items) != 1 else ''} · AED {amt:,.0f} due", "columns": SHEET_COLS,
                    "rows": [[i.get("customer_name") or "—", i.get("mobile") or "—", i.get("scheme_type") or "—", f"{i.get('installments_paid') or 0}/{i.get('installments_total') or '—'}",
                              f"{float(i.get('first_installment_amount') or 0):,.0f}", _ddmm(i["next_payment_date"]), str(i["days_overdue"]), str(i["months_missed"]), f"{_due_amount(i):,.0f}"] for i in items]})
    return out


async def build_overdue_sheet(branch: str) -> dict:
    rows = await overdue_rows(branches={branch})
    last = await db[BATCHES].find_one({}, {"_id": 0, "report_as_of": 1}, sort=[("uploaded_at", -1)]) or {}
    sections = _overdue_sections(rows)
    return {"branch": branch, "as_of": last.get("report_as_of"), "customers": len(rows), "sellers": len(sections), "amount_due": round(sum(s["amount_due"] for s in sections), 2),
            "three_months_plus": sum(1 for r in rows if r["months_missed"] >= 3), "sections": sections}


def _overdue_pdf(sheet: dict) -> bytes:
    from helpers.pdf_table import generate_sections_pdf
    kpis = [("Customers overdue", str(sheet["customers"])), ("Sellers", str(sheet["sellers"])), ("Amount due", f"AED {sheet['amount_due']:,.0f}"), ("3+ months unpaid", str(sheet["three_months_plus"]))]
    period = f"Latest instalment report {_ddmm(sheet['as_of']) if sheet.get('as_of') else '—'} · follow-up week of {_ddmm(_iso(_week_start(_today_uae())))}"
    secs = [{k: s[k] for k in ("heading", "columns", "rows")} for s in sheet["sections"]]
    return generate_sections_pdf(f"Scheme instalments overdue — {sheet['branch']}", secs, period_label=period, summary_kpis=kpis,
                                 note="Amount due = missed months × instalment (capped at the remaining balance). Customers unpaid for 3+ months put the seller's scheme incentive at risk (100 % / 50 % deduction as per policy).")


def _overdue_html(sheet: dict) -> str:
    head = (f"<div style='font-family:Arial,sans-serif;color:#222'><h2 style='color:#C04365;margin:0 0 6px'>Scheme instalments overdue — {sheet['branch']}</h2>"
            f"<p style='margin:0 0 10px;color:#555'>Monday follow-up list from the latest instalment report ({_ddmm(sheet['as_of']) if sheet.get('as_of') else '—'}). "
            f"<b>{sheet['customers']}</b> customer(s) · <b>{sheet['sellers']}</b> seller(s) · <b>AED {sheet['amount_due']:,.0f}</b> due · <b>{sheet['three_months_plus']}</b> unpaid 3+ months.</p>")
    body = ""
    for s in sheet["sections"]:
        trs = "".join("<tr>" + "".join(f"<td style='padding:3px 8px;border-bottom:1px solid #eee;font-size:12px'>{c}</td>" for c in row) + "</tr>" for row in s["rows"][:40])
        more = f"<p style='margin:2px 0 0;color:#777;font-size:11px'>+{len(s['rows']) - 40} more in the attached PDF</p>" if len(s["rows"]) > 40 else ""
        body += (f"<h3 style='margin:14px 0 4px;font-size:14px'>{s['heading']}</h3><table style='border-collapse:collapse'><tr>"
                 + "".join(f"<th style='text-align:left;padding:3px 8px;font-size:11px;color:#777;border-bottom:2px solid #ddd'>{c}</th>" for c in SHEET_COLS) + f"</tr>{trs}</table>{more}")
    return head + body + "<p style='margin:14px 0 0;color:#777;font-size:12px'>Printable PDF attached. Unpaid 3+ months affects the seller's scheme incentive. Automated message — please do not reply.</p></div>"


async def _store_recipients(branch: str, pol: dict) -> list:
    extra = (pol.get("overdue_sheet_emails") or {}).get(branch) or ""
    out = {e.strip().lower() for e in re.split(r"[,;\s]+", extra) if "@" in e}
    br = await db.branches.find_one({"$or": [{"branch_id": branch}, {"name": branch}, {"branch_name": branch}]}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    ids = [x for x in (br.get("manager_id"), br.get("director_id")) if x]
    async for u in db.users.find({"is_active": {"$ne": False}, "$or": [{"employee_id": {"$in": ids}}, {"role": {"$in": ["manager", "director"]}}]}, {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1, "work_email": 1, "email": 1}):
        if u.get("employee_id") in ids or normalize_branch(u.get("branch_id") or "") == branch:
            e = official_email(u)
            if e:
                out.add(e)
    return sorted(out)


async def send_overdue_sheets(dry_run: bool = False, branches: Optional[set] = None, requested_by: str = "scheduler") -> dict:
    """One e-mail per store (manager + director official e-mails + any extra addresses in the policy) with its overdue scheme customers grouped by seller."""
    import asyncio
    from routes.email_service import send_email_with_attachments
    pol = await load_policy()
    stores = sorted(b for b in await db[COL].distinct("store_branch", {"source": "pos_report"}) if b and (branches is None or b in branches))
    out = []
    for b in stores:
        sheet = await build_overdue_sheet(b)
        if not sheet["customers"]:
            continue
        rcpts = await _store_recipients(b, pol)
        row = {"branch": b, "customers": sheet["customers"], "sellers": sheet["sellers"], "amount_due": sheet["amount_due"], "three_months_plus": sheet["three_months_plus"], "recipients": rcpts,
               "status": "preview" if dry_run else "no recipients" if not rcpts else "pending", "top_sellers": [{"seller": s["seller"], "customers": s["customers"], "amount_due": s["amount_due"]} for s in sheet["sections"][:5]]}
        if not dry_run and rcpts:
            pdf = await asyncio.to_thread(_overdue_pdf, sheet)
            try:
                r = await send_email_with_attachments(to_emails=rcpts, subject=f"Scheme instalments overdue — {b} — {sheet['customers']} customers · AED {sheet['amount_due']:,.0f} (week of {_ddmm(_iso(_week_start(_today_uae())))})",
                                                      html_body=_overdue_html(sheet), attachments=[(f"scheme_overdue_{b.replace(' ', '_')}_{_iso(_today_uae())}.pdf", pdf, "application/pdf")])
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            row["status"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
        out.append(row)
    res = {"at": _now().isoformat(), "dry_run": dry_run, "by": requested_by, "stores": out, "customers": sum(x["customers"] for x in out), "amount_due": round(sum(x["amount_due"] for x in out), 2)}
    if not dry_run:
        await db[SHEET_LOG].insert_one({**res, "log_id": str(uuid.uuid4())})
        res.pop("_id", None)
        await db.settings.update_one({"setting_type": "scheme_overdue_sheet_last_run"}, {"$set": {"setting_type": "scheme_overdue_sheet_last_run", "run": res}}, upsert=True)
    return res


@router.get("/scheme-overdue-sheet/pdf")
async def overdue_sheet_pdf(request: Request, branch: str = Query(...)):
    import asyncio
    from fastapi.responses import Response
    me = current_actor(request)
    if not _is_management(me):
        raise HTTPException(status_code=403, detail="Not permitted")
    b = normalize_branch(branch)
    allowed = await _allowed_for(me)
    if allowed is not None and b not in allowed:
        raise HTTPException(status_code=403, detail="That store is outside your scope")
    sheet = await build_overdue_sheet(b)
    content = await asyncio.to_thread(_overdue_pdf, sheet)
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="scheme_overdue_{b.replace(" ", "_")}_{_iso(_today_uae())}.pdf"'})


@router.post("/scheme-overdue-sheet/send")
async def overdue_sheet_send(request: Request, dry_run: bool = Query(True), branch: Optional[str] = Query(None)):
    me = current_actor(request)
    if not _is_management(me):
        raise HTTPException(status_code=403, detail="Not permitted")
    allowed = await _allowed_for(me)
    want = {normalize_branch(branch)} if branch else None
    if allowed is not None:
        want = (want & allowed) if want else allowed
        if not want:
            raise HTTPException(status_code=403, detail="That store is outside your scope")
    return await send_overdue_sheets(dry_run=dry_run, branches=want, requested_by=str(me.get("employee_id") or ""))


@cron_router.post("/scheme-overdue-sheet")
async def cron_overdue_sheet(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    run_id, dup = _gate(request, "scheme-overdue-sheet:")
    if dup:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)

    async def work():
        try:
            logger.info("[scheme-overdue-sheet] %s → %s", run_id, await run_overdue_sheet_job())
        except Exception as e:  # noqa: BLE001
            logger.error("[scheme-overdue-sheet] %s failed: %s", run_id, e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)


# ── pt.531 — the three jobs above as plain functions (also run by routes/scheduled_jobs on the server's own clock) ──
async def run_weekly_payout_job() -> dict:
    pol = await load_policy()
    if not pol.get("auto_generate"):
        return {"skipped": "auto-generate is off in the scheme policy"}
    ws = _week_start(_today_uae()) - timedelta(days=7)
    if await db[RUNS].find_one({"week_start": _iso(ws), "status": {"$in": ["paid", "partial"]}}):
        return {"skipped": f"week of {_iso(ws)} already paid"}
    run = await generate_run(ws, "scheduler")
    await _notify_sheet_ready(run)
    return {"week_start": _iso(ws), "payable": run["totals"]["payable"], "sellers": run["totals"]["sellers"]}


async def run_customer_nudge_job() -> dict:
    out: dict = {}
    try:
        res = await run_customer_nudges()
        out["due_tomorrow"] = res.get("sent", res.get("reason"))
    except Exception as e:  # noqa: BLE001
        logger.error("[scheme-nudge] failed: %s", e)
        out["due_tomorrow"] = f"error: {str(e)[:160]}"
    try:
        from routes.scheme_crm import run_overdue_nudges
        res = await run_overdue_nudges()
        out["overdue"] = res.get("sent", res.get("reason"))
    except Exception as e:  # noqa: BLE001
        logger.error("[scheme-overdue-nudge] failed: %s", e)
        out["overdue"] = f"error: {str(e)[:160]}"
    return out


async def run_overdue_sheet_job() -> dict:
    try:
        from routes.scheme_crm import snapshot_trend
        await snapshot_trend()
    except Exception as e:  # noqa: BLE001
        logger.error("[scheme-trend] snapshot failed: %s", e)
    pol = await load_policy()
    if not pol.get("overdue_sheet_enabled"):
        return {"skipped": "overdue sheet is off in the scheme policy"}
    res = await send_overdue_sheets()
    return {"stores": len(res["stores"]), "customers": res["customers"]}
