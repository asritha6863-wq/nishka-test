"""pt.491 — AUTOMATIC scheme reminders + monthly scheme collection summary.

Reminders (OFF until head office switches them on in Scheme Customers): at most TWO automatic WhatsApps per instalment —
`days_before` the due date ("due on …") and `days_after` it when still unpaid ("was due on …"). They go at `hour_uae`
(19:00) and ONLY when that day's Installment Report is uploaded; if the upload finishes later they go right after it.
Only Active / Overdue schemes — Closed, Fund Transfer, Withdrawn, Completed and Pending are never messaged.

Monthly summary: once the month-end report is in (uploaded on/after the 1st), every Store Director gets one WhatsApp +
bell with their stores' instalments due vs collected for the month that ended.
"""
import asyncio
import calendar
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException, Query, Request

from database import db
from helpers.branch_scope import normalize_branch
from helpers.email_settings import normalize_phone_intl
from helpers.session_auth import current_actor
from routes.scheme_targets import BATCHES, COL, _ddmm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scheme-auto", tags=["Scheme automatic reminders"])

KEY = "scheme_auto_reminders"
LOG = "scheme_auto_reminder_log"
MONTHLY_LOG = "scheme_collection_summary_log"
DEFAULTS = {"enabled": False, "days_before": 3, "days_after": 4, "hour_uae": 19, "monthly_enabled": False}  # both OFF until head office switches them on
CATCH_UP_DAYS = 2  # an evening without an upload is caught up on the next two evenings, never later
DAILY_CAP = 400
RECENT_MANUAL_DAYS = 3
RUNNING_RX = {"$regex": "^(active|overdue)$", "$options": "i"}
HO_ROLES = {"superadmin", "hr", "coo", "chairman", "md"}
AUTO_ACTOR = {"employee_id": "auto", "name": "Automatic reminder"}
FIELDS = {"_id": 0, "invoice_number": 1, "customer_name": 1, "mobile": 1, "scheme_type": 1, "store_branch": 1, "next_payment_date": 1, "first_installment_amount": 1,
          "installments_paid": 1, "installments_total": 1, "balance_amount": 1, "pos_status": 1, "scheme_status": 1, "employee_name": 1, "crm": 1, "followup": 1}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uae_now() -> datetime:
    return _now() + timedelta(hours=4)


def _aware(v):
    return v.replace(tzinfo=timezone.utc) if isinstance(v, datetime) and v.tzinfo is None else v


def can_edit(me: dict) -> bool:
    return bool(me) and ((me.get("role") or "").lower() in HO_ROLES or me.get("is_admin") is True or str(me.get("employee_id") or "") == "007")


def _require_edit(request: Request) -> dict:
    me = current_actor(request)
    if not can_edit(me):
        raise HTTPException(status_code=403, detail="Only head office (owner / HR / admin) can manage the automatic reminders")
    return me


async def get_settings() -> dict:
    d = await db.settings.find_one({"setting_type": KEY}, {"_id": 0}) or {}
    return {**DEFAULTS, **{k: d[k] for k in DEFAULTS if k in d}, "updated_at": d.get("updated_at"), "updated_by": d.get("updated_by"),
            "updated_by_name": d.get("updated_by_name"), "last_run": d.get("last_run"), "monthly_last": d.get("monthly_last")}


async def latest_upload() -> Optional[dict]:
    """The newest Installment Report upload with its UAE date and whether it finished writing."""
    b = await db[BATCHES].find_one({}, {"_id": 0, "batch_id": 1, "uploaded_at": 1, "report_as_of": 1, "writing": 1, "failed": 1, "filtered_export": 1, "rows": 1, "filename": 1},
                                   sort=[("uploaded_at", -1)])
    if not b:
        return None
    ua = _aware(b.get("uploaded_at"))
    b["uploaded_at"] = ua.isoformat() if isinstance(ua, datetime) else ua
    b["uploaded_uae_date"] = (ua + timedelta(hours=4)).date().isoformat() if isinstance(ua, datetime) else None
    b["ready"] = not b.get("writing") and not b.get("failed")
    return b


def rules_text(cfg: dict) -> dict:
    ex = date(2026, 12, 25)
    return {"example_due": _ddmm(ex.isoformat()), "before": _ddmm((ex - timedelta(days=cfg["days_before"])).isoformat()),
            "after": _ddmm((ex + timedelta(days=cfg["days_after"])).isoformat()), "hour": f"{cfg['hour_uae']:02d}:00"}


# ───────────────────────────── who gets what today ─────────────────────────────
def _amount(v) -> str:
    return f"{float(v or 0):,.0f}"


async def _template_plan(d: dict, kind: str, phones: dict, statuses: dict) -> dict:
    from helpers.customer_wa_templates import SCHEME_DUE_SOON, SCHEME_OVERDUE
    from routes.scheme_reminders import TEMPLATE, template_status

    async def st(name):
        if name not in statuses:
            statuses[name] = await template_status(name)
        return statuses[name]
    store = (d.get("store_branch") or "").title()
    phone = phones.get(normalize_branch(d.get("store_branch") or "")) or ""
    first = (str(d.get("customer_name") or "Customer").strip().split() or ["Customer"])[0].title()
    scheme = (d.get("scheme_type") or "scheme").title()
    due = _ddmm(d.get("next_payment_date"))
    if kind == "pre":
        if not phone:
            return {"error": "store phone missing"}
        if await st(SCHEME_DUE_SOON) != "approved":
            return {"error": "'due soon' message waiting for Meta approval"}
        return {"kind": "due_soon", "template": SCHEME_DUE_SOON, "values": [first, scheme, _amount(d.get("first_installment_amount")), due, store, phone]}
    amt = _amount((d.get("crm") or {}).get("amount_due") or d.get("first_installment_amount"))
    if phone and await st(SCHEME_OVERDUE) == "approved":
        return {"kind": "overdue", "template": SCHEME_OVERDUE, "values": [first, scheme, amt, due, store, phone]}
    if await st(TEMPLATE) == "approved":
        return {"kind": "overdue", "template": TEMPLATE, "values": [first, scheme, amt, due, store]}
    return {"error": "overdue message waiting for Meta approval"}


async def build_plan(today: date, cfg: dict, branches: Optional[set] = None, with_templates: bool = True) -> dict:
    """Every customer due an automatic message today, and why the others are left out."""
    from routes.scheme_crm import ensure_crm_fresh
    from routes.scheme_reminders import store_phones
    await ensure_crm_fresh()
    pre_from, pre_to = (today + timedelta(days=1)).isoformat(), (today + timedelta(days=int(cfg["days_before"]) + 1)).isoformat()
    a = int(cfg["days_after"])
    windows = {"pre": {"crm.state": {"$in": ["active", "due_soon"]}, "next_payment_date": {"$gte": pre_from, "$lt": pre_to}},
               "post": {"crm.state": "overdue", "crm.days_overdue": {"$gte": a, "$lte": a + CATCH_UP_DAYS}}}
    scope = {"store_branch": {"$in": sorted(branches)}} if branches else {}
    excluded: Dict[str, int] = {}
    for kind, w in windows.items():  # closed / fund transfer / completed / pending in the same date window — never messaged
        date_w = {"next_payment_date": w["next_payment_date"]} if kind == "pre" else {"crm.days_overdue": w["crm.days_overdue"]}
        async for g in db[COL].aggregate([{"$match": {"source": "pos_report", **scope, **date_w, "pos_status": {"$not": re.compile("^(active|overdue)$", re.I)}}}, {"$group": {"_id": "$pos_status", "n": {"$sum": 1}}}]):
            k = str(g["_id"] or "No status").strip().title()
            excluded[k] = excluded.get(k, 0) + g["n"]
    phones = await store_phones()
    statuses: dict = {}
    recent_cut = _now() - timedelta(days=RECENT_MANUAL_DAYS)
    items: List[dict] = []
    skipped: Dict[str, int] = {}
    for kind, w in windows.items():
        q = {"source": "pos_report", "pos_status": RUNNING_RX, "scheme_status": {"$nin": ["Closed", "Completed", "Withdrawn"]}, **scope, **w}
        docs = await db[COL].find(q, FIELDS).sort([("next_payment_date", 1), ("invoice_number", 1)]).to_list(None)
        dues = {(d["invoice_number"], str(d.get("next_payment_date") or "")[:10]) for d in docs}
        sent = {(r["invoice_number"], r["due"]) async for r in db[LOG].find({"kind": kind, "ok": True, "invoice_number": {"$in": [x[0] for x in dues]}}, {"_id": 0, "invoice_number": 1, "due": 1})}
        for d in docs:
            due = str(d.get("next_payment_date") or "")[:10]
            why = None
            if not normalize_phone_intl(d.get("mobile")):
                why = "no customer mobile"
            elif float(d.get("first_installment_amount") or 0) <= 0:
                why = "no instalment amount"
            elif d.get("installments_total") and int(d.get("installments_paid") or 0) >= int(d["installments_total"]):
                why = "all instalments paid"
            elif (d["invoice_number"], due) in sent:
                why = "already sent for this instalment"
            elif isinstance(_aware((d.get("followup") or {}).get("wa_reminder_at")), datetime) and _aware(d["followup"]["wa_reminder_at"]) >= recent_cut:
                why = f"reminded by hand in the last {RECENT_MANUAL_DAYS} days"
            plan = None
            if not why and with_templates:
                plan = await _template_plan(d, kind, phones, statuses)
                why = plan.get("error")
            if why:
                skipped[why] = skipped.get(why, 0) + 1
                continue
            crm = d.get("crm") or {}
            items.append({"invoice_number": d["invoice_number"], "customer": d.get("customer_name"), "store": normalize_branch(d.get("store_branch") or "") or "—",
                          "seller": d.get("employee_name"), "kind": kind, "due": due, "status": d.get("pos_status"),
                          "amount": round(float((crm.get("amount_due") if kind == "post" else 0) or d.get("first_installment_amount") or 0), 2),
                          "days": int(crm.get("days_overdue") or 0) if kind == "post" else (date.fromisoformat(due) - today).days,
                          "mobile": (normalize_phone_intl(d.get("mobile")) or "")[-3:].rjust(8, "•"), "_doc": d, "_plan": plan})
    by_store: Dict[str, dict] = {}
    for it in items:
        s = by_store.setdefault(it["store"], {"pre": 0, "post": 0})
        s[it["kind"]] += 1
    stores = sorted({normalize_branch(b) for b in await db[COL].distinct("store_branch", {"source": "pos_report", **scope}) if b})
    return {"date": today.isoformat(), "items": items, "skipped": skipped, "excluded_status": excluded, "cap": DAILY_CAP,
            "by_store": [{"store": b, **by_store.get(b, {"pre": 0, "post": 0}), "phone": phones.get(b, "")} for b in stores],
            "pre_window": [pre_from, (today + timedelta(days=int(cfg["days_before"]))).isoformat()], "post_days": [a, a + CATCH_UP_DAYS], "templates": statuses}


def _public(plan: dict, limit: int = 300) -> dict:
    out = {k: v for k, v in plan.items() if k != "items"}
    out["total"] = len(plan["items"])
    out["pre"] = sum(1 for i in plan["items"] if i["kind"] == "pre")
    out["post"] = out["total"] - out["pre"]
    out["items"] = [{k: v for k, v in i.items() if not k.startswith("_")} for i in plan["items"][:limit]]
    if plan["items"]:
        from helpers.customer_wa_templates import fill
        from routes.scheme_reminders import TEMPLATE, _fill_v1
        for kind in ("pre", "post"):
            it = next((i for i in plan["items"] if i["kind"] == kind and i.get("_plan")), None)
            if it:
                p = it["_plan"]
                out[f"sample_{kind}"] = fill(p["template"], p["values"]) if p["template"] != TEMPLATE else _fill_v1(p["values"])
    return out


# ───────────────────────────── the evening run ─────────────────────────────
async def run_reminders(force: bool = False, branches: Optional[set] = None, by: str = "scheduler") -> dict:
    """Scheduler entry (force=False). `force`/`branches` are for tests only: skip the clock/upload gate, limit to QA stores."""
    from routes.scheme_reminders import _send_one
    cfg = await get_settings()
    now = _uae_now()
    today = now.date()
    if not cfg["enabled"]:
        return {"skipped": True, "reason": "automatic reminders are switched off"}
    up = await latest_upload()
    if not force:
        if now.hour < int(cfg["hour_uae"]):
            return {"skipped": True, "reason": "before send time"}
        if not up or up.get("uploaded_uae_date") != today.isoformat() or not up["ready"]:
            return {"skipped": True, "reason": "today's Installment Report is not uploaded yet"}
        if up.get("filtered_export"):
            return {"skipped": True, "reason": "today's report is an Overdue-only export — waiting for the full report"}
    run_key = f"{today.isoformat()}|{(up or {}).get('batch_id') or '-'}" + ("|test" if force else "")
    claim = await db.settings.update_one({"setting_type": KEY, "last_run.key": {"$ne": run_key}},
                                         {"$set": {"last_run": {"key": run_key, "date": today.isoformat(), "status": "running", "started_at": _now().isoformat(), "by": by}}})
    if not claim.modified_count:
        return {"skipped": True, "reason": "already ran for today's upload"}
    plan = await build_plan(today, cfg, branches)
    sent = failed = 0
    errors: Dict[str, int] = {}
    for it in plan["items"][:DAILY_CAP]:
        log_id = str(uuid.uuid4())
        await db[LOG].insert_one({"log_id": log_id, "invoice_number": it["invoice_number"], "due": it["due"], "kind": it["kind"], "store": it["store"],
                                  "customer": it["customer"], "amount": it["amount"], "at": _now(), "run_key": run_key, "ok": False, "status": "sending"})
        try:
            r = await _send_one(it["_doc"], it["_plan"], AUTO_ACTOR, tag=f"scheme_auto_{it['kind']}")
        except Exception as e:  # noqa: BLE001
            r = {"success": False, "error": str(e)[:120]}
        ok = bool(r.get("success"))
        await db[LOG].update_one({"log_id": log_id}, {"$set": {"ok": ok, "status": "sent" if ok else ("preview" if r.get("suppressed") else "failed"),
                                                               "error": None if ok else (r.get("error") or "not sent"), "template": it["_plan"]["template"]}})
        if ok:
            sent += 1
        else:
            failed += 1
            k = "preview — sending switched off" if r.get("suppressed") else str(r.get("error") or "not sent")[:120]
            errors[k] = errors.get(k, 0) + 1
        await asyncio.sleep(0.25)
    res = {"key": run_key, "date": today.isoformat(), "status": "done", "finished_at": _now().isoformat(), "by": by, "sent": sent, "failed": failed, "errors": errors,
           "pre": sum(1 for i in plan["items"] if i["kind"] == "pre"), "post": sum(1 for i in plan["items"] if i["kind"] == "post"),
           "over_cap": max(0, len(plan["items"]) - DAILY_CAP), "skipped": plan["skipped"], "report": (up or {}).get("filename")}
    await db.settings.update_one({"setting_type": KEY}, {"$set": {"last_run": res}})
    logger.info("[scheme-auto] %s → sent %s, failed %s", run_key, sent, failed)
    return res


# ───────────────────────────── monthly collection summary ─────────────────────────────
def _due_day(jd: date, y: int, m: int) -> date:
    return date(y, m, min(jd.day, calendar.monthrange(y, m)[1]))


async def collection_month(y: int, m: int, branches: Optional[set] = None, as_of: Optional[date] = None) -> dict:
    """Instalments that fell due in the month (running schemes, counted from the joining date) and how many are paid.
    Closed / Fund Transfer / Withdrawn / Pending schemes are left out; the joining instalment counts as a new scheme."""
    from routes.scheme_payouts import ENDED
    q: dict = {"source": "pos_report", "first_installment_amount": {"$gt": 0}}
    if branches:
        q["store_branch"] = {"$in": sorted(branches)}
    per: Dict[str, dict] = {}
    async for d in db[COL].find(q, {"_id": 0, "store_branch": 1, "invoice_date": 1, "installments_total": 1, "installments_paid": 1, "first_installment_amount": 1, "pos_status": 1}):
        st = str(d.get("pos_status") or "").strip().upper()
        if st in ENDED or st in ("PENDING", ""):
            continue
        try:
            jd = date.fromisoformat(str(d.get("invoice_date") or "")[:10])
        except ValueError:
            continue
        i = (y - jd.year) * 12 + (m - jd.month)
        inst = float(d.get("first_installment_amount") or 0)
        p = per.setdefault(normalize_branch(d.get("store_branch") or "") or "—", {"due_n": 0, "due_aed": 0.0, "paid_n": 0, "paid_aed": 0.0, "new_n": 0, "new_aed": 0.0})
        if i == 0:
            if not as_of or jd <= as_of:
                p["new_n"] += 1
                p["new_aed"] += inst
            continue
        n = int(d.get("installments_total") or 0)
        if i < 1 or (n and i >= n) or (as_of and _due_day(jd, y, m) > as_of):
            continue
        p["due_n"] += 1
        p["due_aed"] += inst
        if int(d.get("installments_paid") or 0) >= i + 1:
            p["paid_n"] += 1
            p["paid_aed"] += inst
    stores = []
    tot = {"due_n": 0, "due_aed": 0.0, "paid_n": 0, "paid_aed": 0.0, "new_n": 0, "new_aed": 0.0}
    for b, p in sorted(per.items()):
        if not (p["due_n"] or p["new_n"]):
            continue
        for k in tot:
            tot[k] += p[k]
        stores.append(_finish(b, p))
    return {"month": f"{y}-{m:02d}", "label": f"{calendar.month_name[m]} {y}", "as_of": as_of.isoformat() if as_of else None, "stores": stores, "total": _finish("ALL", tot)}


def _finish(b: str, p: dict) -> dict:
    return {"store": b, **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in p.items()}, "unpaid_n": p["due_n"] - p["paid_n"],
            "unpaid_aed": round(p["due_aed"] - p["paid_aed"], 2), "rate_pct": round(p["paid_aed"] / p["due_aed"] * 100, 1) if p["due_aed"] else None}


def _store_line(s: dict) -> str:
    if not s["due_n"]:
        return f"{s['store']}: no instalments due yet · new {s['new_n']} (AED {s['new_aed']:,.0f})"
    rate = f" · {s['rate_pct']:.0f}%" if s.get("rate_pct") is not None else ""
    return (f"{s['store']}: due {s['due_n']} (AED {s['due_aed']:,.0f}) · collected {s['paid_n']} (AED {s['paid_aed']:,.0f}{rate})"
            f" · unpaid {s['unpaid_n']} (AED {s['unpaid_aed']:,.0f}) · new {s['new_n']}")


MAX_TEXT = 850  # one WhatsApp alert variable stays well under Meta's 1,024-character body limit


def summary_texts(first: str, data: dict, stores: List[dict], report_as_of: Optional[str]) -> List[str]:
    """One message — or several when a director has many stores — each under MAX_TEXT characters."""
    as_of = f" (report of {_ddmm(report_as_of)})" if report_as_of else ""
    head = f"Hi {first}. Scheme collection for {data['label']}{as_of}: "
    tail = ". Unpaid customers: Nishka One → Scheme Customers → Overdue."
    tot = ""
    if len(stores) > 1:
        t = {k: sum(s[k] for s in stores) for k in ("due_aed", "paid_aed")}
        tot = f" | Your stores: collected AED {t['paid_aed']:,.0f} of AED {t['due_aed']:,.0f}" + (f" · {t['paid_aed'] / t['due_aed'] * 100:.0f}%" if t["due_aed"] else "")
    lines = [_store_line(s) for s in stores]
    out, cur = [], []
    for ln in lines:
        if cur and len(head) + len(" | ".join(cur + [ln])) + len(tot) + len(tail) > MAX_TEXT:
            out.append(cur)
            cur = []
        cur.append(ln)
    out.append(cur)
    return [head + " | ".join(chunk) + (tot if i == len(out) - 1 else "") + tail for i, chunk in enumerate(out)]


async def run_monthly(force: bool = False, dry_run: bool = False, only_me: Optional[dict] = None, year: Optional[int] = None, month: Optional[int] = None, by: str = "scheduler") -> dict:
    from helpers.notifications import create_notification
    from routes.otp_auth import _choose_otp_mobile
    from routes.sales_dashboard.targets import branch_directors
    from routes.whatsapp_service import send_whatsapp_text
    cfg = await get_settings()
    now = _uae_now()
    prev = now.date().replace(day=1) - timedelta(days=1)
    y, m = year or prev.year, month or prev.month
    key = f"{y}-{m:02d}"
    month_end = date(y, m, calendar.monthrange(y, m)[1])
    up = await latest_upload()
    if not force:
        if not cfg["monthly_enabled"]:
            return {"skipped": True, "reason": "monthly summary is switched off"}
        if now.hour < int(cfg["hour_uae"]):
            return {"skipped": True, "reason": "before send time"}
        if (cfg.get("monthly_last") or {}).get("month") == key:
            return {"skipped": True, "reason": "already sent for this month"}
        if not up or not up["ready"] or up.get("filtered_export") or (up.get("uploaded_uae_date") or "") <= month_end.isoformat():
            return {"skipped": True, "reason": f"waiting for the {calendar.month_name[m]} month-end report"}
    data = await collection_month(y, m)
    by_store = {s["store"]: s for s in data["stores"]}
    per: Dict[str, List[dict]] = {}
    no_director = []
    if only_me:
        per[str(only_me["employee_id"])] = data["stores"]
    else:
        for b, s in by_store.items():
            ds = await branch_directors(b)
            if not ds:
                no_director.append(b)
            for d in ds:
                per.setdefault(d, []).append(s)
    msgs = []
    for eid, stores in per.items():
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password": 0}) or {}
        if not u or u.get("is_active") is False or (u.get("is_test_account") and not only_me):
            continue
        first = (u.get("name") or "").split()[0].title() if u.get("name") else "there"
        msgs.append({"employee_id": eid, "name": u.get("name"), "stores": [s["store"] for s in stores], "texts": summary_texts(first, data, stores, (up or {}).get("report_as_of")),
                     "has_mobile": bool(_choose_otp_mobile(u)[0]) and not u.get("is_test_account"), "_u": u})
    out = {"month": key, "label": data["label"], "summary": data, "no_director": no_director, "report_as_of": (up or {}).get("report_as_of")}
    if dry_run:
        return {"dry_run": True, **out, "messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in msgs]}
    if not only_me:  # claim the month first so two workers / a restart never send it twice
        await db.settings.update_one({"setting_type": KEY}, {"$setOnInsert": {"setting_type": KEY}}, upsert=True)
        claim = await db.settings.update_one({"setting_type": KEY, "monthly_last.month": {"$ne": key}}, {"$set": {"monthly_last": {"month": key, "status": "sending", "at": _now().isoformat()}}})
        if not claim.modified_count and not force:
            return {"skipped": True, "reason": "already sent for this month"}
    sent, belled = [], []
    for mm in msgs:
        u = mm.pop("_u")
        try:
            await create_notification(f"Scheme collection — {data['label']}", " ".join(t.split(": ", 1)[-1] for t in mm["texts"]), "scheme_collection_summary",
                                      recipient_employee_id=mm["employee_id"], reference_type="scheme", reference_id=key)
            belled.append(mm["employee_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[scheme-monthly] bell to %s failed: %s", mm["employee_id"], e)
        mob, _ch = _choose_otp_mobile(u)
        if mob and not u.get("is_test_account"):
            ok = False
            for text in mm["texts"]:
                try:
                    r = await send_whatsapp_text(mob, text, context={"module": "scheme_collection", "kind": "scheme_collection_summary", "employee_id": mm["employee_id"]})
                    ok = ok or bool(r.get("success"))
                except Exception as e:  # noqa: BLE001
                    logger.warning("[scheme-monthly] WhatsApp to %s failed: %s", mm["employee_id"], e)
            if ok:
                sent.append(mm["employee_id"])
    at = _now().isoformat()
    await db[MONTHLY_LOG].insert_one({"log_id": str(uuid.uuid4()), "at": at, "by": by, "only_me": bool(only_me), "month": key, "messages": msgs, "whatsapp_sent": sent, "belled": belled,
                                      "no_director": no_director})
    if not only_me:
        await db.settings.update_one({"setting_type": KEY}, {"$set": {"monthly_last": {"month": key, "status": "sent", "at": at, "by": by, "directors": len(msgs), "whatsapp": len(sent)}}})
    return {**out, "directors": len(msgs), "whatsapp_sent": sent, "belled": belled, "messages": msgs}


# ───────────────────────────── scheduler ─────────────────────────────
_task = None


async def _loop():
    logger.info("[scheme-auto] evening reminder + monthly summary scheduler started")
    await asyncio.sleep(180)
    while True:
        for fn in (run_reminders, run_monthly):
            try:
                res = await fn()
                if not res.get("skipped"):
                    logger.info("[scheme-auto] %s: %s", fn.__name__, {k: res.get(k) for k in ("sent", "failed", "month", "directors")})
            except Exception as e:  # noqa: BLE001
                logger.error("[scheme-auto] %s error: %s", fn.__name__, e)
        await asyncio.sleep(300)


def start_scheme_auto_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())


async def auto_enabled() -> bool:
    """The old freeform nudges stand down while the automatic reminders are on (never two systems messaging a customer)."""
    return bool((await get_settings())["enabled"])


# ───────────────────────────── API ─────────────────────────────
@router.get("/settings")
async def read_settings(request: Request):
    me = _require_edit(request)
    from routes.scheme_reminders import store_phones
    cfg = await get_settings()
    up = await latest_upload()
    today = _uae_now().date().isoformat()
    recent = await db[LOG].find({"ok": True}, {"_id": 0}).sort("at", -1).limit(30).to_list(None)
    for r in recent:
        r["at"] = _aware(r["at"]).isoformat() if isinstance(r.get("at"), datetime) else r.get("at")
    phones = await store_phones()
    stores = sorted({normalize_branch(b) for b in await db[COL].distinct("store_branch", {"source": "pos_report"}) if b})
    return {**cfg, "rules": rules_text(cfg), "can_edit": True, "me": me.get("employee_id"), "upload": up, "uploaded_today": bool(up and up.get("uploaded_uae_date") == today and up["ready"]),
            "today": today, "store_phones": [{"store": b, "phone": phones.get(b, "")} for b in stores], "recent": recent, "cap": DAILY_CAP, "catch_up_days": CATCH_UP_DAYS}


@router.put("/settings")
async def write_settings(request: Request, body: dict = Body(...)):
    me = _require_edit(request)
    upd: dict = {}
    for k in ("enabled", "monthly_enabled"):
        if k in body:
            upd[k] = bool(body[k])
    for k, lo, hi in (("days_before", 1, 10), ("days_after", 1, 15), ("hour_uae", 12, 23)):
        if k in body:
            try:
                v = int(body[k])
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"{k} must be a whole number")
            if not lo <= v <= hi:
                raise HTTPException(status_code=400, detail=f"{k} must be between {lo} and {hi}")
            upd[k] = v
    if not upd:
        raise HTTPException(status_code=400, detail="Nothing to change")
    cur = await get_settings()
    upd.update(updated_at=_now().isoformat(), updated_by=str(me.get("employee_id") or ""), updated_by_name=me.get("name"))
    await db.settings.update_one({"setting_type": KEY}, {"$set": {"setting_type": KEY, **upd}}, upsert=True)
    await db.scheme_policy_audit.insert_one({"at": _now(), "by": me.get("employee_id"), "area": "automatic reminders",
                                             "changes": {k: {"from": cur.get(k), "to": v} for k, v in upd.items() if k in DEFAULTS and cur.get(k) != v}})
    return await read_settings(request)


@router.get("/preview")
async def preview(request: Request, day: Optional[str] = Query(None, description="YYYY-MM-DD, default today (UAE)")):
    _require_edit(request)
    cfg = await get_settings()
    try:
        d = date.fromisoformat(day) if day else _uae_now().date()
    except ValueError:
        raise HTTPException(status_code=400, detail="day must be YYYY-MM-DD")
    return _public(await build_plan(d, cfg))


@router.get("/monthly/preview")
async def monthly_preview(request: Request, year: Optional[int] = Query(None), month: Optional[int] = Query(None, ge=1, le=12)):
    _require_edit(request)
    return await run_monthly(force=True, dry_run=True, year=year, month=month)


@router.post("/monthly/send-me")
async def monthly_send_me(request: Request, year: Optional[int] = Query(None), month: Optional[int] = Query(None, ge=1, le=12)):
    """Test: the company-wide summary to the caller only (bell + WhatsApp)."""
    me = _require_edit(request)
    res = await run_monthly(force=True, only_me=me, year=year, month=month, by=str(me.get("employee_id") or ""))
    return {k: v for k, v in res.items() if k != "messages"} | {"messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in res.get("messages") or []]}
